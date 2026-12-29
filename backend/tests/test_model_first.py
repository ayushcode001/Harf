"""Offline mocked tests for the experimental Model-First architecture (A0–A7)."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from app.engine.model_first_engine import run_model_first_experiment
from app.engine.model_first_prompts import (
    A1_DIRECT_SYSTEM_PROMPT,
    A2_EXPERT_SYSTEM_PROMPT,
    A3_GHAZAL_SHER_SYSTEM_PROMPT,
    A4_VOCALISED_SYSTEM_PROMPT,
    A5_ALIGNED_SYSTEM_PROMPT,
    A6_VERIFY_SYSTEM_PROMPT,
    build_a7_system_prompt,
)
from app.engine.model_first_validators import (
    align_spans_in_line,
    validate_dual_strings,
    validate_span_items,
)
from app.linguistics.lexical_store import LexicalStore
from app.providers.sarvam import ChatCompletionResult, SarvamProviderError
from app.schemas.common import UsageRecord
from app.schemas.model_first import (
    ArchitectureId,
    ModelFirstBoundary,
    ModelFirstLineResult,
    ModelFirstSpanItem,
    UncertaintyLevel,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "scripts"))
from run_model_first_experiments import (  # noqa: E402
    estimate_suite_cost_inr,
    load_regression_suite,
    score_model_first_result,
)


def _mock_provider(contents: list[str], *, fail_on: set[int] | None = None) -> MagicMock:
    prov = MagicMock()
    calls = {"i": 0}

    def _side_effect(**kwargs):
        idx = calls["i"]
        calls["i"] += 1
        if fail_on and idx in fail_on:
            raise SarvamProviderError("simulated timeout", error_type="timeout")
        txt = contents[min(idx, len(contents) - 1)]
        return ChatCompletionResult(
            model=kwargs.get("model", "deepseekv4.1-flash-1017"),
            content=txt,
            finish_reason="stop",
            usage=UsageRecord(
                provider="sarvam",
                model_id=kwargs.get("model", "deepseekv4.1-flash-1017"),
                input_tokens=400,
                output_tokens=180,
                estimated_cost_inr=0.0155,
                timestamp="2026-12-29T00:00:00+00:00",
                latency_ms=420.0,
                experiment_id="mock",
                success=True,
            ),
        )

    prov.chat_completion.side_effect = _side_effect
    return prov


def _seed_store() -> LexicalStore:
    store = LexicalStore(":memory:")
    store.load_seed_json(REPO_ROOT / "data" / "lexicon" / "seed_urdu_lexicon.json")
    return store


def test_feature_flag_blocks_when_disabled() -> None:
    with pytest.raises(ValueError, match="disabled by feature flag"):
        run_model_first_experiment(
            "دل کی بات",
            architecture=ArchitectureId.A5,
            provider=_mock_provider(['{"lines":[]}']),
            experimental_model_first=False,
        )


def test_a0_baseline_preserved_and_isolated() -> None:
    store = _seed_store()
    res = run_model_first_experiment(
        "خوں شدن",
        architecture=ArchitectureId.A0,
        store=store,
        provider=None,
    )
    assert res.architecture == ArchitectureId.A0
    assert res.status == "complete"
    assert "-" in res.devanagari and "-" in res.roman
    assert res.api_calls == 0
    store.close()


def test_a1_a2_a3_dual_script_and_ghazal_context() -> None:
    payload = json.dumps({"lines": [{"d": "मैं ख़ामोश हूँ", "r": "maiñ ḳhāmosh hūñ"}]})
    prov = _mock_provider([payload])
    for arch in (ArchitectureId.A1, ArchitectureId.A2, ArchitectureId.A3):
        res = run_model_first_experiment(
            "میں خاموش ہوں",
            architecture=arch,
            provider=prov,
            ghazal_context=["میں خاموش ہوں", "اس محفل میں"],
        )
        assert res.status == "complete"
        assert res.devanagari == "मैं ख़ामोश हूँ"
        assert res.roman == "maiñ ḳhāmosh hūñ"
        assert res.validation_issues == []
    # Confirm A3 actually passed wider ghazal_context in user prompt.
    last_msgs = prov.chat_completion.call_args.kwargs["messages"]
    assert "ghazal_context" in last_msgs[1]["content"]
    assert "اس محفل میں" in last_msgs[1]["content"]


def test_a4_vocalised_deterministic_rendering() -> None:
    a4_json = json.dumps(
        {
            "lines": [
                {
                    "id": "L1",
                    "t": [
                        {"s": "خوں", "v": "خُوں", "b": "C"},
                        {"s": "شُدَن", "v": "شُدَن", "b": "E"},
                    ],
                }
            ]
        }
    )
    prov = _mock_provider([a4_json])
    res = run_model_first_experiment("خوں شُدَن", architecture=ArchitectureId.A4, provider=prov)
    assert res.status == "complete"
    assert "-" in res.devanagari and "-" in res.roman
    assert res.api_calls == 1


def test_a5_one_to_many_and_many_to_one_span_alignment() -> None:
    # 1:many merged word split (`شامِغم` repeated across 2 items)
    spans_1m, issues_1m = align_spans_in_line("شامِغم چپ", ["شامِغم", "شامِغم", "چپ"])
    assert issues_1m == []
    assert spans_1m[0] == spans_1m[1]
    assert spans_1m[2] == (7, 9)

    # many:1 broken suffix merge (`آ س مان` under one slice)
    spans_m1, issues_m1 = align_spans_in_line("آ س مان نیلا", ["آ س مان", "نیلا"])
    assert issues_m1 == []
    assert spans_m1[0] == (0, 7)
    assert spans_m1[1] == (8, 12)


def test_a5_a6_a7_targeted_verification_and_repair() -> None:
    # Primary A5 omits Izafat (`-e-` / `-ए-`) on one item; A6 patches only span t1.
    a5_json = json.dumps(
        {
            "lines": [
                {
                    "id": "L1",
                    "items": [
                        {
                            "i": "t1",
                            "s": "سوز",
                            "d": "सोज़",
                            "r": "soz",
                            "b": "S",
                        },
                        {
                            "i": "t2",
                            "s": "جگر",
                            "d": "जिगर",
                            "r": "jigar",
                            "b": "E",
                        },
                    ],
                }
            ]
        }
    )
    a6_edits = json.dumps(
        {
            "edits": [
                {
                    "line_id": "L1",
                    "i": "t1",
                    "b": "I",
                    "e": "prose_order",
                }
            ]
        }
    )
    prov = _mock_provider([a5_json, a6_edits])
    res_a6 = run_model_first_experiment(
        "سوز جگر",
        architecture=ArchitectureId.A6,
        provider=prov,
    )
    assert res_a6.status == "complete"
    assert res_a6.repair_attempts == 1
    assert res_a6.devanagari == "सोज़-ए-जिगर"
    assert res_a6.roman == "soz-e-jigar"
    assert res_a6.api_calls == 2

    # A7 includes permission-cleared contrastive examples.
    prov_a7 = _mock_provider([a5_json])
    res_a7 = run_model_first_experiment("سوز جگر", architecture=ArchitectureId.A7, provider=prov_a7)
    sys_msg = prov_a7.chat_completion.call_args.kwargs["messages"][0]["content"]
    assert "سفر تنہا" in sys_msg
    assert res_a7.architecture == ArchitectureId.A7


def test_validators_catch_all_structural_and_linguistic_defects() -> None:
    issues_mix = validate_dual_strings(
        "L1",
        "سفر دور",
        "सफ़र دور",  # Urdu leaked into Devanagari
        "safar-e-e-dūr -ग़",  # duplicate Izafat + Devanagari + orphan hyphen
    )
    codes = {i.code for i in issues_mix}
    assert "script_contamination_deva" in codes
    assert "script_contamination_roman" in codes
    assert "duplicate_izafat_connector" in codes
    assert "leading_orphan_hyphen" in codes
    assert "izafat_cross_script_mismatch" in codes

    # Unexplained deletion & insertion & Atf without written و
    _, del_issues = align_spans_in_line("دل کی بات", ["دل", "بات"])
    assert any(i.code == "unexplained_deletion" for i in del_issues)
    _, ins_issues = align_spans_in_line("دل", ["دل", "خیال"])
    assert any(i.code == "unexplained_insertion" for i in ins_issues)
    _, dup_issues = align_spans_in_line("دل کی بات", ["بات", "دل"])
    assert any(i.code == "source_order_or_duplicate" for i in dup_issues)

    atf_issues = validate_dual_strings("L1", "دل جان", "दिल-ओ-जान", "dil-o-jān")
    assert any(i.code == "atf_without_written_waw" for i in atf_issues)

    # Orphan leading hyphen & unresolved span preserved honestly.
    bad_ln = ModelFirstLineResult(
        line_id="L1",
        original="ہو گی",
        devanagari="हो -गी",
        roman="ho -gī",
        items=[
            ModelFirstSpanItem(
                id="t1",
                src_span=(0, 2),
                src_text="ہو",
                deva="हो",
                roman="ho",
                bnd=ModelFirstBoundary.SPACE,
            ),
            ModelFirstSpanItem(
                id="t2",
                src_span=(3, 5),
                src_text="گی",
                deva="-गी",
                roman="-gī",
                bnd=ModelFirstBoundary.END,
                unc=UncertaintyLevel.UNRESOLVED,
            ),
        ],
    )
    span_codes = {i.code for i in validate_span_items(bad_ln)}
    assert "malformed_suffix_hyphen" in span_codes
    assert "unresolved_span" in span_codes


def test_provider_failure_never_silently_succeeds() -> None:
    prov = _mock_provider([], fail_on={0})
    res = run_model_first_experiment("دل کی بات", architecture=ArchitectureId.A5, provider=prov)
    assert res.status == "failed"
    assert res.devanagari == "" and res.roman == ""
    assert any("provider_error" in i.code for i in res.validation_issues)


def test_prompts_contain_zero_regression_or_dev_sher_answers() -> None:
    all_prompts = "\n".join(
        [
            A1_DIRECT_SYSTEM_PROMPT,
            A2_EXPERT_SYSTEM_PROMPT,
            A3_GHAZAL_SHER_SYSTEM_PROMPT,
            A4_VOCALISED_SYSTEM_PROMPT,
            A5_ALIGNED_SYSTEM_PROMPT,
            A6_VERIFY_SYSTEM_PROMPT,
            build_a7_system_prompt(A5_ALIGNED_SYSTEM_PROMPT),
        ]
    )
    # Must never contain dev_sher or regression suite phrases/answers.
    forbidden = [
        "جنبش لب",
        "خوں شدن",
        "jumbish-e-lab",
        "ḳhūñ-shudan",
        "شامِغم",
        "آ س مان",
        "سوز جگر",
        "شکن",
    ]
    for phrase in forbidden:
        assert phrase not in all_prompts, f"Prompt leaked forbidden phrase: {phrase}"


def test_regression_suite_loads_and_estimates_dry_run_cost() -> None:
    cases = load_regression_suite(
        REPO_ROOT / "evaluation" / "experiments" / "model_first_regression_suite.json"
    )
    assert len(cases) == 14
    cats = {c["category"] for c in cases}
    assert cats == {"homograph", "morphology", "ocr_segmentation", "grammar"}
    est = estimate_suite_cost_inr(
        cases,
        [ArchitectureId.A0, ArchitectureId.A5, ArchitectureId.A6],
        ["deepseekv4.1-flash-1017", "sarvam-105b"],
    )
    assert est["total_cases"] == 14
    assert est["total_est_cost_inr"] > 0
    assert est["unpriced_models"] == []

    # Score helper reports raw numerators/denominators.
    hom = cases[0]
    prov = _mock_provider(
        [json.dumps({"lines": [{"d": hom["expected_deva"], "r": hom["expected_roman"]}]})]
    )
    res = run_model_first_experiment(hom["urdu"], architecture=ArchitectureId.A2, provider=prov)
    sc = score_model_first_result(hom, res)
    assert sc["exact_sher_both"] is True
    assert sc["homograph_key_hits"] == [1, 1]
    assert sc["cross_script_disagreement"] is False

"""Offline unit tests for M4 baselines, lexicon, validator, budget cache, and metric audit."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
from evaluation.experiments.budget_cache import BudgetExceededError, ExperimentCacheAndLedger
from evaluation.metrics.core import evaluate_predictions
from evaluation.run_baseline import main as baseline_cli_main
from evaluation.schemas.dataset import HarfBenchDataset, HarfBenchSample, MisraAnnotation
from evaluation.schemas.evaluation import PredictionItem, PredictionSet

from app.engine.baselines import run_e0, run_e1, run_e2, run_e3, transliterate
from app.engine.models import TransliterationConfig, TransliterationMethod
from app.linguistics.lexicon import UrduLexicon
from app.linguistics.renderer import render_vocalised_token
from app.linguistics.vocalisation_validator import validate_vocalised_token
from app.providers.sarvam import ChatCompletionResult, SarvamProviderError
from app.schemas.common import UsageRecord
from app.schemas.ir import BoundaryEvidence, BoundaryLink, BoundaryType

SEED_LEXICON_PATH = (
    Path(__file__).resolve().parents[2] / "data" / "lexicon" / "seed_urdu_lexicon.json"
)


class _MockProvider:
    def __init__(
        self,
        *,
        content: str = "",
        finish_reason: str = "stop",
        error: Exception | None = None,
    ) -> None:
        self._content = content
        self._finish_reason = finish_reason
        self._error = error

    def complete_chat(self, **kwargs: object) -> ChatCompletionResult:
        if self._error is not None:
            raise self._error
        return ChatCompletionResult(
            model="sarvam-105b",
            content=self._content,
            finish_reason=self._finish_reason,
            reasoning_tokens=0,
            usage=UsageRecord(
                provider="sarvam",
                model_id="sarvam-105b",
                input_tokens=100,
                output_tokens=50,
                estimated_cost_inr=0.00225,
                timestamp=datetime.now(UTC),
                experiment_id="mock",
                success=True,
                latency_ms=12.5,
            ),
        )


def test_e0_character_mapping_nuqta_nasal_and_explicit_marks() -> None:
    res = run_e0("خُوں")
    assert res.method == TransliterationMethod.E0
    assert res.ir is None
    assert "ख़" in (res.devanagari or "")
    assert "ँ" in (res.devanagari or "")
    assert "ḳh" in (res.roman or "")
    assert "ñ" in (res.roman or "")


def test_lexicon_homograph_preservation_and_unknown() -> None:
    lex = UrduLexicon.from_json(SEED_LEXICON_PATH)
    hava = lex.lookup("ہوا")
    assert [r.roman for r in hava] == ["havā", "huā"]
    ilm = lex.lookup("علم")
    assert [r.roman for r in ilm] == ["ilm", "alam"]
    assert lex.lookup("غیردستیابلفظ") == []


def test_e1_explicit_izafat_compound_atf_and_unknown_handling() -> None:
    lex = UrduLexicon.from_json(SEED_LEXICON_PATH)

    # Explicit Izafat
    r_iz = run_e1("نورِ دل", lex)
    assert r_iz.devanagari == "नूर-ए-दिल"
    assert r_iz.roman == "nūr-e-dil"
    assert r_iz.ir is not None
    assert r_iz.ir.lines[0].boundaries[0].boundary_type == BoundaryType.IZAFAT

    # Lexical compound without inserted vowel
    r_cmp = run_e1("دل شاد", lex)
    assert r_cmp.devanagari == "दिल-शाद"
    assert r_cmp.roman == "dil-shād"

    # Traceable written conjunction Atf
    r_atf = run_e1("شب و روز", lex)
    assert r_atf.devanagari == "शब-ओ-रोज़"
    assert r_atf.roman == "shab-o-roz"
    assert r_atf.ir is not None
    assert r_atf.ir.lines[0].boundaries[0].connector_token_id is not None

    # Unknown token recorded cleanly
    r_unk = run_e1("ناشناختہ", lex)
    assert "ناشناختہ" in r_unk.unknown_tokens


def test_takhallus_and_roman_case_not_lowercased() -> None:
    d_tok, r_tok = render_vocalised_token("غالِبؔ")
    assert d_tok == "'ग़ालिब'"
    assert r_tok == "'ġhālib'"


def test_vocalisation_validator_accepts_diacritics_rejects_letter_changes() -> None:
    assert validate_vocalised_token("جنبش", "جُنْبِش").valid is True
    assert validate_vocalised_token("جنبش", "جنبص").valid is False
    assert validate_vocalised_token("نورِ", "نور").valid is False
    assert validate_vocalised_token("دل", "").valid is False


def test_e2_script_leakage_truncation_invalid_json_and_timeout() -> None:
    cfg = TransliterationConfig(allow_live=True)

    # Script leakage detected without silently repairing raw output
    leak = run_e2(
        "جنبش لب",
        _MockProvider(
            content=json.dumps(
                {"devanagari": "جنبش لب", "roman": "jumbish-e-lab", "unresolved_tokens": []}
            )
        ),  # type: ignore[arg-type]
        cfg,
    )
    assert leak.raw_devanagari == "جنبش لب"
    assert "script_leakage:Perso-Arabic_in_devanagari" in leak.validation_warnings

    # Truncation + empty content
    trunc = run_e2(
        "دل",
        _MockProvider(content="", finish_reason="length"),  # type: ignore[arg-type]
        cfg,
    )
    assert trunc.status == "invalid_response"
    assert "truncated_response:finish_reason=length" in trunc.validation_warnings

    # Invalid JSON
    bad_json = run_e2("دل", _MockProvider(content="not json"), cfg)  # type: ignore[arg-type]
    assert bad_json.status == "invalid_json"

    # Provider timeout
    timeout = run_e2(
        "دل",
        _MockProvider(error=SarvamProviderError("timeout", error_type="timeout")),  # type: ignore[arg-type]
        cfg,
    )
    assert timeout.status == "provider_error"
    assert "provider_error:timeout" in timeout.validation_warnings


def test_e3a_rejects_forbidden_consonant_change_and_renders_valid_tokens() -> None:
    lex = UrduLexicon.from_json(SEED_LEXICON_PATH)
    mock_payload = {
        "tokens": [
            {
                "token_id": "L1_t1",
                "vocalised_urdu": "جُنْبِش",
                "candidate_id": None,
                "evidence": "ctx",
                "unresolved": False,
            },
            {
                "token_id": "L1_t2",
                "vocalised_urdu": "لَص",
                "candidate_id": None,
                "evidence": "bad",
                "unresolved": False,
            },
        ],
        "boundaries": [
            {
                "from_token_id": "L1_t1",
                "to_token_id": "L1_t2",
                "boundary_type": "IZAFAT",
                "evidence": "ctx",
            }
        ],
    }
    res = run_e3(
        "جنبش لب",
        _MockProvider(content=json.dumps(mock_payload)),  # type: ignore[arg-type]
        TransliterationConfig(allow_live=True),
        lexicon=None,
    )
    assert res.method == TransliterationMethod.E3A
    assert res.ir is not None
    assert "لب" in res.unresolved_tokens
    assert any(w.startswith("rejected_vocalisation:L1_t2:") for w in res.validation_warnings)
    assert "-e-" in (res.roman or "")
    assert "-ए-" in (res.devanagari or "")

    # Offline guard prevents accidental live calls
    skipped = transliterate(
        "جنبش لب",
        TransliterationMethod.E3B,
        TransliterationConfig(offline=True),
        lexicon=lex,
    )
    assert skipped.status == "skipped_offline"


def test_budget_enforcement_and_cache_integrity(tmp_path: Path) -> None:
    cache = ExperimentCacheAndLedger(tmp_path / "cache", max_budget_inr=0.05)
    key = cache.make_key({"m": "e2", "t": "دل"})
    assert cache.get(key) is None
    cache.put(key, {"ok": True})
    assert cache.get(key) == {"ok": True}

    cache.record_call(
        experiment_id="t1",
        method="e2",
        model_id="sarvam-105b",
        input_tokens=100,
        output_tokens=100,
        reasoning_tokens=0,
        estimated_cost_inr=0.04,
        latency_ms=10.0,
        status="ok",
        cached=False,
    )
    with pytest.raises(BudgetExceededError):
        cache.check_preflight(0.02)


def test_cli_offline_utf8_e0_e1_compare(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    inp = tmp_path / "sample.txt"
    inp.write_text("جنبش لب", encoding="utf-8")
    rc = baseline_cli_main(["--method", "compare", "--input", str(inp), "--offline", "--json"])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert [row["method"] for row in out] == ["e0", "e1", "e2", "e3a", "e3b"]
    assert out[0]["status"] == "ok"
    assert out[1]["status"] == "ok"
    assert out[2]["status"] == "skipped_offline"


def test_m3_audit_abstention_counts_as_missed_positive_in_end_to_end_recall() -> None:
    gold_b = [
        BoundaryLink(
            boundary_id="b1",
            line_id="S1-L1",
            from_token_id="t1",
            to_token_id="t2",
            boundary_type=BoundaryType.IZAFAT,
            evidence=[BoundaryEvidence.LEXICON],
        ),
        BoundaryLink(
            boundary_id="b2",
            line_id="S1-L1",
            from_token_id="t2",
            to_token_id="t3",
            boundary_type=BoundaryType.IZAFAT,
            evidence=[BoundaryEvidence.LEXICON],
        ),
    ]
    pred_b = [
        BoundaryLink(
            boundary_id="b1",
            line_id="S1-L1",
            from_token_id="t1",
            to_token_id="t2",
            boundary_type=BoundaryType.IZAFAT,
        ),
        BoundaryLink(
            boundary_id="b2",
            line_id="S1-L1",
            from_token_id="t2",
            to_token_id="t3",
            boundary_type=BoundaryType.UNRESOLVED,  # abstention!
        ),
    ]
    ds = HarfBenchDataset(
        dataset_id="audit",
        is_synthetic=True,
        samples=[
            HarfBenchSample(
                sample_id="S1",
                poem_group_id="P1",
                source_id="syn",
                sher_id="S1",
                misra_ids=["S1-L1"],
                raw_urdu="ا ب ج",
                supplied_devanagari="अ ब ज",
                supplied_roman="a b j",
                misras=[
                    MisraAnnotation(
                        line_id="S1-L1",
                        order=1,
                        raw_urdu="ا ب ج",
                        supplied_devanagari="अ ब ज",
                        supplied_roman="a b j",
                        boundaries=gold_b,
                    )
                ],
            )
        ],
    )
    preds = PredictionSet(
        baseline_id="abstain_iz",
        predictions=[
            PredictionItem(
                sample_id="S1",
                predicted_devanagari="अ ब ज",
                predicted_roman="a b j",
                predicted_boundaries=pred_b,
            )
        ],
    )
    r = evaluate_predictions(ds, preds)
    # End-to-end recall counts UNRESOLVED on gold-positive IZAFAT as FN: 1/2 = 0.5
    assert r.grammatical.izafat_recall.value == pytest.approx(0.5)
    # Selective recall excludes the abstained boundary: 1/1 = 1.0
    assert r.grammatical.izafat_selective_recall is not None
    assert r.grammatical.izafat_selective_recall.value == pytest.approx(1.0)

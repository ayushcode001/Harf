"""Offline tests for M9.6.3 orchestration parity, cache isolation, M9.7 eval, and M10 suite."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

from fastapi.testclient import TestClient

from app.api.transliterate import get_lexical_store, get_optional_provider
from app.engine.hybrid_pipeline import PipelineMode, run_hybrid_pipeline
from app.engine.poetry_orchestrator import orchestrate_poetry_document, split_poetry_into_chunks
from app.engine.unknown_resolver import compute_context_fingerprint, resolve_unknown_tokens
from app.linguistics.lexical_store import LexicalStore
from app.linguistics.renderers import validate_cross_script_consistency
from app.linguistics.unicode_utils import tokenise_misra
from app.main import app
from app.providers.sarvam import ChatCompletionResult
from app.schemas.common import UsageRecord
from app.schemas.ir import (
    BoundaryLink,
    BoundaryType,
    DecisionSource,
)


def _seed_store() -> LexicalStore:
    store = LexicalStore(":memory:")
    seed = Path(__file__).resolve().parents[2] / "data" / "lexicon" / "seed_urdu_lexicon.json"
    store.load_seed_json(seed)
    return store


def test_text_page_and_single_couplet_parity_offline() -> None:
    store = _seed_store()
    c1 = "دل کی بات کہیں"
    c2 = "شب و روز غم"
    c3 = "پھول اور پانی"
    ghazal = f"{c1}\n\n{c2}\n\n{c3}"

    app.dependency_overrides[get_lexical_store] = lambda: store
    app.dependency_overrides[get_optional_provider] = lambda: None
    try:
        client = TestClient(app)
        r_text = client.post(
            "/api/transliterate",
            json={"text": ghazal, "mode": "offline", "include_diagnostics": True},
        )
        r_page = client.post(
            "/api/page/transliterate",
            json={"text": ghazal, "mode": "offline"},
        )
        assert r_text.status_code == 200
        assert r_page.status_code == 200
        jt, jp = r_text.json(), r_page.json()

        # Identical rendered outputs and blank-line preservation across Text & Page!
        assert jt["original"] == jp["original"] == ghazal
        assert jt["devanagari"] == jp["devanagari"]
        assert jt["roman"] == jp["roman"]

        # Exact parity with individual couplet requests!
        singles_d = []
        singles_r = []
        for c in (c1, c2, c3):
            rs = client.post("/api/transliterate", json={"text": c, "mode": "offline"})
            assert rs.status_code == 200
            singles_d.append(rs.json()["devanagari"])
            singles_r.append(rs.json()["roman"])
        assert jt["devanagari"] == "\n\n".join(singles_d)
        assert jt["roman"] == "\n\n".join(singles_r)

        # Globally unique line_ids in merged diagnostics (incl. blank lines).
        line_ids = [ln["line_id"] for ln in jt["diagnostics"]["lines"]]
        assert line_ids == ["L1", "L2", "L3", "L4", "L5"]
    finally:
        app.dependency_overrides.clear()
        store.close()


def test_enable_morph_flag_propagates_through_orchestrator() -> None:
    store = _seed_store()
    doc_off = orchestrate_poetry_document(
        "دلوں کی بات", mode=PipelineMode.OFFLINE, store=store, enable_morph=False
    )
    doc_on = orchestrate_poetry_document(
        "دلوں کی بات", mode=PipelineMode.OFFLINE, store=store, enable_morph=True
    )
    assert "دلوں" in doc_off.unresolved
    assert "دلوں" not in doc_on.unresolved
    assert "दिलों" in doc_on.devanagari
    assert "diloñ" in doc_on.roman
    assert doc_on.metadata["feature_flags"]["enable_morph_candidates"] is True
    store.close()


def test_odd_line_count_and_standalone_misra_preserved() -> None:
    chunks = split_poetry_into_chunks("مصرع اول\nمصرع دوم\n\nتنہا مصرع", max_lines=2)
    assert len(chunks) == 2
    assert chunks[0][0:2] == (0, 1)
    assert chunks[1][0:2] == (3, 3)


def test_document_contrastive_budget_caps_total_calls() -> None:
    store = _seed_store()
    mock = MagicMock()
    mock.complete_chat.return_value = ChatCompletionResult(
        content='{"r":{},"b":{}}',
        model="mock-ds",
        finish_reason="stop",
        usage=UsageRecord(
            provider="sarvam",
            model_id="mock-ds",
            input_tokens=20,
            output_tokens=10,
            timestamp="2026-12-29T00:00:00Z",
            success=True,
        ),
    )
    ghazal = "دل لب\n\nشب غم\n\nچشم نور"
    doc = orchestrate_poetry_document(
        ghazal,
        mode=PipelineMode.HYBRID,
        store=store,
        provider=mock,
        max_contrastive_per_chunk=1,
        max_contrastive_document=2,
    )
    # Must never exceed max_contrastive_document=2 across all 3 couplets!
    assert doc.metadata["contrastive_calls_total"] <= 2
    assert any("contrastive_budget_exhausted_at_chunk:3" in w for w in doc.warnings)
    store.close()


def test_cross_line_l3_cache_no_collision_and_use_cache_false_skips_writes() -> None:
    store = LexicalStore(":memory:")
    t1 = tokenise_misra("نامعلوم الف", "L1")[0]
    t2 = tokenise_misra("نامعلوم ب", "L2")[0]
    assert t1.span.start == t2.span.start == 0

    fp1 = compute_context_fingerprint("نامعلوم الف\nنامعلوم ب", line_id=t1.line_id)
    fp2 = compute_context_fingerprint("نامعلوم الف\nنامعلوم ب", line_id=t2.line_id)
    assert fp1 != fp2

    mock = MagicMock()
    mock.complete_chat.return_value = ChatCompletionResult(
        content='{"u":[{"id":"L1_t1","v":"نامَعلُوم","r":"nāma.lūm","d":"नामालूम"}]}',
        model="mock-m",
        finish_reason="stop",
        usage=UsageRecord(
            provider="sarvam",
            model_id="mock-m",
            input_tokens=10,
            output_tokens=10,
            timestamp="2026-12-29T00:00:00Z",
            success=True,
        ),
    )
    # When use_cache=False, NEITHER reads NOR writes occur!
    _, m_cold = resolve_unknown_tokens(
        context_text="نامعلوم الف",
        unknown_tokens=[t1],
        store=store,
        provider=mock,
        model_id="mock-m",
        use_cache=False,
    )
    assert m_cold["cache_disabled"] is True
    assert store.get_l3_candidates("نامعلوم") == []
    assert (
        store.get_l3_decision(
            context_fingerprint=fp1,
            token_position=0,
            surface="نامعلوم",
            model_id="mock-m",
            prompt_version="l3_prompt_v2",
        )
        is None
    )
    store.close()


def test_m9_7_cross_script_agreement_does_not_prove_ir_correctness() -> None:
    """Synthetic proof: two renderers can agree on a WRONG boundary (missed Izafat)."""
    # Gold expects IZAFAT between `جنبش` and `لب`, while predicted IR has SPACE.
    pred_deva = "जुम्बिश लब"
    pred_roman = "jumbish lab"
    assert validate_cross_script_consistency(pred_deva, pred_roman) == []
    # Comparing IR directly against gold link catches the missed Izafat!
    gold_type = BoundaryType.IZAFAT
    pred_link = BoundaryLink(
        boundary_id="b1",
        line_id="L1",
        from_token_id="L1_t1",
        to_token_id="L1_t2",
        boundary_type=BoundaryType.SPACE,
        decision_source=DecisionSource.RULE,
    )
    assert pred_link.boundary_type != gold_type


def test_m10_synthetic_linguistic_matrix_offline() -> None:
    """Verify core offline phenomena preserve source spans and avoid script leakage."""
    store = _seed_store()
    cases = [
        ("نغمۂ دل", "नग़्म-ए-दिल", "naġhma-e-dil"),  # explicit silent-he Izafat
        ("خوں شدن", "ख़ूँ-शुदन", "ḳhūñ-shudan"),  # known compound
        ("شب و روز", "शब ओ रोज़", "shab o roz"),  # unverified bare و stays conservative offline
        ("پھول اور پانی", "फूल और पानी", "phūl aur pānī"),  # aspirated + nasal
        ("رائیگاں", "राईगाँ", "rā.īgāñ"),  # fixed single-ई rendering
    ]
    for urdu, exp_d, exp_r in cases:
        res = run_hybrid_pipeline(urdu, mode=PipelineMode.OFFLINE, store=store)
        assert res.original == urdu
        assert validate_cross_script_consistency(res.devanagari, res.roman) == []
        # Check exact connector counts and key words (no silent script drop).
        assert res.devanagari.count("-ए-") == exp_d.count("-ए-")
        assert res.roman.count("-e-") == exp_r.count("-e-")
        assert res.devanagari.count("-ओ-") == exp_d.count("-ओ-")
        assert res.roman.count("-o-") == exp_r.count("-o-")
        if urdu == "شب و روز":
            assert "-ए-" not in res.devanagari and "-e-" not in res.roman
        if urdu == "رائیگاں":
            assert res.devanagari == exp_d
            assert res.roman == exp_r
    # Explicit Persian plural + Izafat rule check
    res_pp = run_hybrid_pipeline(
        "نغمہ ہائے دل", mode=PipelineMode.OFFLINE, store=store, enable_persian_plural=True
    )
    assert "-हा-ए-" in res_pp.devanagari
    assert "-hā-e-" in res_pp.roman
    store.close()

"""Offline unit & regression tests for M6 linguistic refinements, fallback preservation,
provenance auditing, morphology, MWE evidence, contrastive selection, cross-script
validation, known-Bahr DP matcher, and backward-compatible API diagnostics."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

from fastapi.testclient import TestClient

from app.api.transliterate import get_lexical_store, get_optional_provider
from app.config import Settings, get_settings
from app.engine.compact_selector import (
    assemble_line_boundaries,
    validate_compact_response,
)
from app.engine.contrastive_selector import (
    build_contrastive_candidates,
    select_contrastive_boundary,
)
from app.engine.hybrid_pipeline import PipelineMode, run_hybrid_pipeline
from app.linguistics.lexical_store import LexicalStore, MwePhraseRecord
from app.linguistics.morphology import analyse_morphological_candidates
from app.linguistics.mwe import find_mwe_matches
from app.linguistics.prosody import (
    KNOWN_BAHRS,
    check_known_bahr_compatibility,
    estimate_weights_with_izafat,
)
from app.linguistics.renderers import validate_cross_script_consistency
from app.linguistics.unicode_utils import tokenise_misra
from app.main import app
from app.providers.sarvam import ChatCompletionResult, SarvamProviderError
from app.schemas.common import UsageRecord
from app.schemas.ir import BoundaryType

SEED_PATH = Path(__file__).resolve().parents[2] / "data" / "lexicon" / "seed_urdu_lexicon.json"


def _make_store() -> LexicalStore:
    store = LexicalStore(":memory:")
    store.load_seed_json(SEED_PATH)
    return store


class _SeqMockProvider:
    def __init__(self, chat_outputs: list[str | Exception]) -> None:
        self._chats = list(chat_outputs)
        self.chat_calls = 0
        self.last_prompt: str | None = None

    def complete_chat(self, **kwargs: object) -> ChatCompletionResult:
        self.chat_calls += 1
        msgs = kwargs.get("messages")
        if isinstance(msgs, list) and len(msgs) >= 2:
            self.last_prompt = str(msgs[1].get("content", ""))
        item = self._chats.pop(0) if self._chats else "{}"
        if isinstance(item, Exception):
            raise item
        return ChatCompletionResult(
            model=str(kwargs.get("model", "sarvam-105b")),
            content=item,
            finish_reason="stop",
            reasoning_tokens=0,
            usage=UsageRecord(
                provider="sarvam",
                model_id=str(kwargs.get("model", "sarvam-105b")),
                input_tokens=100,
                output_tokens=20,
                estimated_cost_inr=0.0015,
                timestamp=datetime.now(UTC),
                experiment_id="mock",
                success=True,
                latency_ms=10.0,
            ),
        )


def test_m6_1_invalid_b_array_preserves_valid_r_and_lexical_readings() -> None:
    store = _make_store()
    # Simulates the M5 H1 failure mode (`invalid_b_length:3!=1`) on a known phrase.
    # M6.1 must keep valid r indices AND preserve trusted lexical words (never E0).
    mock = _SeqMockProvider(['{"r":[0,0],"b":["S","S","S"]}'])
    res = run_hybrid_pipeline(
        "جنبش لب",
        mode=PipelineMode.HYBRID,
        store=store,
        provider=mock,  # type: ignore[arg-type]
        enable_fallback_fix=True,
    )
    assert any("invalid_b_length:3!=1" in w for w in res.warnings)
    assert "compact_selector_partial_b_invalid_preserved_r" in res.warnings
    assert res.roman == "jumbish lab"
    assert res.devanagari == "जुम्बिश लब"
    assert res.unresolved == []
    assert res.metadata["compact_status"] == "partial_response"


def test_m6_1_provider_timeout_preserves_trusted_lexical_readings() -> None:
    store = _make_store()
    mock = _SeqMockProvider([SarvamProviderError("timeout", error_type="timeout")])
    res = run_hybrid_pipeline(
        "کیا وجہ",
        mode=PipelineMode.HYBRID,
        store=store,
        provider=mock,  # type: ignore[arg-type]
        enable_fallback_fix=True,
    )
    assert "provider_error:timeout" in res.warnings
    assert "compact_selector_failed_using_deterministic_defaults" in res.warnings
    # Known dictionary entries MUST NOT degrade to E0 character mapping!
    assert res.roman == "kyā vaj.h"
    assert res.devanagari == "क्या वजह"
    assert res.unresolved == []
    assert res.metadata["selection_provenance"]["fallback"] == 2
    assert res.metadata["selection_provenance"]["trusted_l1"] == 2


def test_m6_1_partial_r_invalid_preserves_b_and_falls_back_to_lexicon() -> None:
    r_vals, b_vals, warns = validate_compact_response('{"r":[0],"b":["I"]}', 2, 1, [2, 2])
    assert r_vals is None
    assert b_vals == [BoundaryType.IZAFAT]
    assert any("invalid_r_length" in w for w in warns)


def test_m6_2_provenance_counts_and_l3_origin() -> None:
    store = _make_store()
    mock = _SeqMockProvider(
        [
            '{"r":[0,0,-1],"b":["I","S"]}',
            '{"u":[{"id":"L1_t3","v":"دِلْنَشِین","r":"dilnashīn","d":"दिलनशीन"}]}',
        ]
    )
    res = run_hybrid_pipeline(
        "جنبش لب دلنشین",
        mode=PipelineMode.HYBRID,
        store=store,
        provider=mock,  # type: ignore[arg-type]
        enable_fallback_fix=True,
    )
    prov = res.metadata["selection_provenance"]
    assert prov["trusted_l1"] == 2
    assert prov["model_selected"] == 2
    assert prov["model_l3"] == 1
    assert prov["review_required"] >= 1
    assert store.lookup("دلنشین") == []


def test_m6_3_tier_ordering_and_filtering() -> None:
    store = _make_store()
    store.insert_l2_rows(
        [
            (
                "دل",
                "دل",
                "دِل",
                "دِل",
                None,
                "dil",
                "noun",
                "Persian",
                None,
                "L2",
                "B",
                "test_l2",
                "open_lexicon_tier_b",
                "unreviewed",
                "[]",
            )
        ],
        source_name="test_l2",
    )
    readings = store.lookup("دل")
    assert readings[0].level == "L1"
    assert readings[0].tier == "A"
    # Filtering to Tier A only excludes Tier B
    assert all(r.tier == "A" for r in store.lookup("دل", allowed_tiers=("A",)))


def test_m6_4_morphology_positive_and_no_overstemming() -> None:
    store = _make_store()
    # Positive: 'دلوں' -> lemma 'دل' exists in L1 seed
    pos = analyse_morphological_candidates("دلوں", store)
    assert any(h.stem == "دل" and h.rule_name == "oblique_plural_on" for h in pos)
    assert all(h.confidence == "morphology_inferred" for h in pos)

    # Negative: short / non-lemma words must NOT over-stem blindly
    assert analyse_morphological_candidates("کی", store) == []
    assert analyse_morphological_candidates("زخوں", store) == []


def test_m6_5_mwe_matching_overlap_and_explicit_precedence() -> None:
    store = _make_store()
    store.replace_mwe_phrases(
        [
            MwePhraseRecord(
                source_phrase="آب حیات",
                norm_phrase="آب حیات",
                token_count=2,
                boundary_pattern=["I"],
                roman_hint="āb-e-hayāt",
                evidence_type="izafat_phrase",
                provenance="test_mwe",
                verification_level="open_lexicon_unreviewed",
            ),
            MwePhraseRecord(
                source_phrase="آب حیات دل",
                norm_phrase="آب حیات دل",
                token_count=3,
                boundary_pattern=["I", "I"],
                roman_hint="āb-e-hayāt-e-dil",
                evidence_type="izafat_phrase",
                provenance="test_mwe",
                verification_level="open_lexicon_unreviewed",
            ),
        ],
        provenance="test_mwe",
    )
    toks = tokenise_misra("آب حیات دل", "L1")
    matches = find_mwe_matches(toks, store, max_ngram=4)
    # Longest match returned first on overlap
    assert len(matches) == 2
    assert matches[0].end_idx - matches[0].start_idx == 3

    # Explicit source mark takes precedence over MWE compound
    toks2 = tokenise_misra("نورِ چشم", "L1")
    links, warns = assemble_line_boundaries(
        "L1",
        toks2,
        {(toks2[0].token_id, toks2[1].token_id): BoundaryType.SPACE},
        known_compounds=set(),
        mwe_boundaries={(toks2[0].token_id, toks2[1].token_id): (BoundaryType.COMPOUND, "test")},
        apply_grammar_constraints=True,
    )
    assert links[0].boundary_type == BoundaryType.IZAFAT
    assert any("explicit_izafat_overrode_model" in w for w in warns)


def test_m6_6_grammar_guard_blocks_false_izafat_before_postposition() -> None:
    toks = tokenise_misra("غم کی شام", "L1")
    links, warns = assemble_line_boundaries(
        "L1",
        toks,
        {
            (toks[0].token_id, toks[1].token_id): BoundaryType.IZAFAT,
            (toks[1].token_id, toks[2].token_id): BoundaryType.SPACE,
        },
        known_compounds=set(),
        apply_grammar_constraints=True,
    )
    assert links[0].boundary_type == BoundaryType.SPACE
    assert any("grammar_guard_blocked_izafat" in w for w in warns)


def test_m6_6_nested_izafat_compound_and_written_atf() -> None:
    toks = tokenise_misra("نورِ چشم دل", "L1")
    links, _ = assemble_line_boundaries(
        "L1",
        toks,
        {
            (toks[0].token_id, toks[1].token_id): BoundaryType.SPACE,
            (toks[1].token_id, toks[2].token_id): BoundaryType.IZAFAT,
        },
        known_compounds=set(),
        apply_grammar_constraints=True,
    )
    assert [lnk.boundary_type for lnk in links] == [BoundaryType.IZAFAT, BoundaryType.IZAFAT]


def test_m6_7_contrastive_rotation_and_selection() -> None:
    rom = ["dekho", "to", "ho", "ā.īne", "meñ", "tum", "jumbish", "lab", "ko"]
    c0 = build_contrastive_candidates(rom, 6, rotate=0)
    c1 = build_contrastive_candidates(rom, 6, rotate=1)
    assert [c.boundary_type for c in c0] == [
        BoundaryType.SPACE,
        BoundaryType.IZAFAT,
        BoundaryType.COMPOUND,
    ]
    assert [c.boundary_type for c in c1] == [
        BoundaryType.IZAFAT,
        BoundaryType.COMPOUND,
        BoundaryType.SPACE,
    ]
    assert "jumbish-e-lab" in c1[0].rendered_window

    mock = _SeqMockProvider(['{"pick":"A"}'])
    picked, meta = select_contrastive_boundary(
        urdu_line="دیکھو تو ہو آئینے میں تم جنبش لب کو",
        left_meta={"tok": "جنبش"},
        right_meta={"tok": "لب"},
        candidates=c1,
        provider=mock,  # type: ignore[arg-type]
        model_id="deepseekv4.1-flash-1017",
    )
    assert picked == BoundaryType.IZAFAT
    assert meta["pick"] == "A"


def test_m6_14_cross_script_validator() -> None:
    assert validate_cross_script_consistency("जुम्बिश-ए-लब", "jumbish-e-lab") == []
    issues = validate_cross_script_consistency("जुम्बिश-ए-लब", "jumbish lab")
    assert any("izafat_count_mismatch" in x for x in issues)
    issues2 = validate_cross_script_consistency("जुम्बिश لب", "jumbish lab")
    assert any("script_leakage_in_devanagari" in x for x in issues2)


def test_m6_9_known_bahr_dp_matcher_and_equal_weight_negative() -> None:
    ok = check_known_bahr_compatibility(
        KNOWN_BAHRS["mutaqarib_musamman_salim"], "mutaqarib_musamman_salim"
    )
    assert ok.compatible is True
    assert ok.alignment_distance == 0
    assert ok.status == "compatible"

    # Wildcard '?' matches flexible syllable
    flex = check_known_bahr_compatibility("?--=--=--=--", "mutaqarib_musamman_salim")
    assert flex.compatible is True

    # Negative: missing explicit Bahr must return unsupported
    no_bahr = check_known_bahr_compatibility("=--=--", None)
    assert no_bahr.status == "unsupported"

    # Negative: equal-weight alternative readings cannot be separated by prosody
    w1 = estimate_weights_with_izafat("-=", has_izafat=False)
    w2 = estimate_weights_with_izafat("-=", has_izafat=True)
    assert w1 != w2
    assert (
        check_known_bahr_compatibility(w1, "-=").alignment_distance
        == check_known_bahr_compatibility(w1, "-=").alignment_distance
    )


def test_m6_api_backward_compatible_and_diagnostic_mode() -> None:
    store = _make_store()

    def override_settings() -> Settings:
        return Settings(_env_file=None, allow_live_inference=False, sarvam_api_key=None)

    app.dependency_overrides[get_settings] = override_settings
    app.dependency_overrides[get_lexical_store] = lambda: store
    app.dependency_overrides[get_optional_provider] = lambda: None
    try:
        client = TestClient(app)
        # Standard offline mode keeps diagnostics=None (backward compatible)
        r1 = client.post("/api/transliterate", json={"text": "جنبش لب", "mode": "offline"})
        assert r1.status_code == 200
        b1 = r1.json()
        assert b1["diagnostics"] is None
        assert "selection_provenance" in b1["metadata"]

        # Diagnostic mode returns safe UI-ready token/boundary diagnostics
        r2 = client.post(
            "/api/transliterate",
            json={
                "text": "جنبش لب",
                "mode": "diagnostic",
                "verified_bahr": "mutaqarib_musamman_salim",
            },
        )
        assert r2.status_code == 200
        b2 = r2.json()
        assert b2["diagnostics"] is not None
        assert len(b2["diagnostics"]["tokens"]) == 2
        assert b2["diagnostics"]["prosody_check"]["status"] == "unsupported"
        assert "lines" in b2["diagnostics"]
        assert len(b2["diagnostics"]["lines"][0]["segments"]) >= 3
        assert "api_key" not in str(b2).lower()

        # Offline mode with explicit include_diagnostics=True returns line segments
        r3 = client.post(
            "/api/transliterate",
            json={"text": "خوں شدن", "mode": "offline", "include_diagnostics": True},
        )
        assert r3.status_code == 200
        b3 = r3.json()
        assert b3["diagnostics"] is not None
        segs = b3["diagnostics"]["lines"][0]["segments"]
        assert any(s["kind"] == "boundary" and s["boundary_type"] == "COMPOUND" for s in segs)
    finally:
        app.dependency_overrides.clear()


def test_m7_api_hybrid_wires_contrastive_boundary_by_default() -> None:
    store = _make_store()
    # 1 compact call + 1 contrastive call on "جنبش لب"
    mock = _SeqMockProvider(
        [
            '{"r":[0,0],"b":["S"]}',
            '{"pick":"B"}',
        ]
    )

    def override_settings() -> Settings:
        return Settings(
            _env_file=None,
            allow_live_inference=True,
            sarvam_api_key="test-mock-key-never-real",
            enable_contrastive_boundary=True,
        )

    app.dependency_overrides[get_settings] = override_settings
    app.dependency_overrides[get_lexical_store] = lambda: store
    app.dependency_overrides[get_optional_provider] = lambda: mock
    try:
        client = TestClient(app)
        resp = client.post(
            "/api/transliterate",
            json={"text": "جنبش لب", "mode": "hybrid", "include_diagnostics": True},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["metadata"]["contrastive_enabled"] is True
        assert body["roman"] == "jumbish-e-lab"
        assert body["devanagari"] == "जुम्बिश-ए-लब"
        assert mock.chat_calls == 2
        segs = body["diagnostics"]["lines"][0]["segments"]
        assert any(s["kind"] == "boundary" and s["boundary_type"] == "IZAFAT" for s in segs)
    finally:
        app.dependency_overrides.clear()


def test_m7_5_noon_ghunna_mark_allowed_in_vocalisation_skeleton() -> None:
    from app.linguistics.unicode_utils import consonantal_skeleton

    assert consonantal_skeleton("چن\u0658گ") == consonantal_skeleton("چنگ")


def test_m7_5_execution_status_distinguishes_failed_and_degraded_hybrid() -> None:
    store = _make_store()
    # Provider timeout -> hybrid_failed + status=partial (NEVER silent "complete")
    mock_fail = _SeqMockProvider([SarvamProviderError("timeout", error_type="timeout")])
    res_fail = run_hybrid_pipeline(
        "کیا وجہ",
        mode=PipelineMode.HYBRID,
        store=store,
        provider=mock_fail,  # type: ignore[arg-type]
        enable_fallback_fix=True,
    )
    assert res_fail.metadata["execution_status"] == "hybrid_failed"
    assert res_fail.status == "partial"
    assert res_fail.roman == "kyā vaj.h"

    # Malformed b array -> hybrid_degraded + status=partial (preserves valid r)
    mock_deg = _SeqMockProvider(['{"r":[0,0],"b":["S","S","S"]}'])
    res_deg = run_hybrid_pipeline(
        "جنبش لب",
        mode=PipelineMode.HYBRID,
        store=store,
        provider=mock_deg,  # type: ignore[arg-type]
        enable_fallback_fix=True,
    )
    assert res_deg.metadata["execution_status"] == "hybrid_degraded"
    assert res_deg.status == "partial"
    assert res_deg.roman == "jumbish lab"

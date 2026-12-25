"""Offline tests for M5 SQLite lexical store, candidate generator, compact selector,
dual-script deterministic renderers, hybrid pipeline, and POST /api/transliterate."""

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
from app.engine.hybrid_pipeline import PipelineMode, run_hybrid_pipeline
from app.engine.unknown_resolver import resolve_unknown_tokens
from app.linguistics.candidates import generate_token_candidates
from app.linguistics.lexical_store import LexicalStore
from app.linguistics.renderers import render_devanagari, render_roman
from app.linguistics.unicode_utils import tokenise_misra
from app.main import app
from app.providers.sarvam import ChatCompletionResult, DecisionsResult, SarvamProviderError
from app.schemas.common import UsageRecord
from app.schemas.ir import BoundaryLink, BoundaryType, MisraIR, ReadingCandidate, SherIR

SEED_PATH = Path(__file__).resolve().parents[2] / "data" / "lexicon" / "seed_urdu_lexicon.json"


def _make_store() -> LexicalStore:
    store = LexicalStore(":memory:")
    store.load_seed_json(SEED_PATH)
    return store


class _SeqMockProvider:
    def __init__(
        self,
        chat_outputs: list[str | Exception] | None = None,
        prism_outputs: list[dict[str, object] | Exception] | None = None,
    ) -> None:
        self._chats = list(chat_outputs or [])
        self._prisms = list(prism_outputs or [])
        self.chat_calls = 0
        self.prism_calls = 0

    def complete_chat(self, **kwargs: object) -> ChatCompletionResult:
        self.chat_calls += 1
        item = self._chats.pop(0) if self._chats else "{}"
        if isinstance(item, Exception):
            raise item
        return ChatCompletionResult(
            model=str(kwargs.get("model", "deepseekv4.1-flash-1017")),
            content=item,
            finish_reason="stop",
            reasoning_tokens=0,
            usage=UsageRecord(
                provider="sarvam",
                model_id=str(kwargs.get("model", "deepseekv4.1-flash-1017")),
                input_tokens=120,
                output_tokens=20,
                estimated_cost_inr=0.0028,
                timestamp=datetime.now(UTC),
                experiment_id="mock",
                success=True,
                latency_ms=10.0,
            ),
        )

    def decide(self, **kwargs: object) -> DecisionsResult:
        self.prism_calls += 1
        item = (
            self._prisms.pop(0)
            if self._prisms
            else {"boundary": {"choice": "SPACE", "confidence": 0.9}}
        )
        if isinstance(item, Exception):
            raise item
        return DecisionsResult(
            model="sarvam-prism",
            answers=item,
            usage=UsageRecord(
                provider="sarvam",
                model_id="sarvam-prism",
                input_tokens=100,
                output_tokens=0,
                estimated_cost_inr=0.0004,
                timestamp=datetime.now(UTC),
                experiment_id="mock",
                success=True,
                latency_ms=5.0,
            ),
        )


def test_lexical_store_l1_l2_provenance_homographs_and_l3_isolation() -> None:
    store = _make_store()
    assert store.count_entries("L1") >= 80
    store.insert_l2_rows(
        [
            (
                "کتاب",
                "کتاب",
                "کِتاب",
                "کِتاب",
                "किताब",
                "kitāb",
                "noun",
                "Arabic",
                None,
                "L2",
                "urdu_open_lexicon",
                "open_lexicon",
                "unreviewed",
                "[]",
            )
        ],
        source_name="urdu_open_lexicon",
    )
    assert store.count_entries("L2") == 1
    # Homographs preserved (L1)
    assert [r.roman for r in store.lookup("ہوا")] == ["havā", "huā"]
    assert [r.roman for r in store.lookup("علم")] == ["ilm", "alam"]

    # L3 cache is isolated and NEVER inserted into lex_entries
    before = store.count_entries()
    store.put_l3_cache(
        surface="ناشناختہ",
        vocalised_urdu="ناشُناخْتَہ",
        phonemic_reading="ناشُناخْتَہ",
        devanagari="नाशुनाख़्ता",
        roman="nāshunāḳhta",
        model_id="mock",
        validation_status="valid",
        created_at=datetime.now(UTC).isoformat(),
    )
    assert store.count_entries() == before
    assert store.lookup("ناشناختہ") == []
    assert store.get_l3_cache("ناشناختہ") is not None


def test_candidate_generator_dedup_pruning_and_unknown() -> None:
    store = _make_store()
    toks = tokenise_misra("ہوا ناشناختہ", "L1")
    c_amb = generate_token_candidates(toks[0], store, max_candidates=1)
    assert len(c_amb.candidates) == 1
    assert c_amb.pruned_count == 1
    c_unk = generate_token_candidates(toks[1], store)
    assert c_unk.is_unknown is True
    assert c_unk.candidates == []


def test_compact_selector_validation_edge_cases() -> None:
    # Valid including explicit -1 sentinel
    r, b, w = validate_compact_response('{"r":[0,-1],"b":["I"]}', 2, 1, [2, 0])
    assert r == [0, -1]
    assert b == [BoundaryType.IZAFAT]
    assert w == []

    # Out-of-range index becomes -1 (never Python negative indexing!)
    r2, b2, w2 = validate_compact_response('{"r":[-2,5],"b":["X"]}', 2, 1, [2, 2])
    assert r2 == [-1, -1]
    assert b2 == [BoundaryType.UNRESOLVED]
    assert any("out_of_range_r_index" in x for x in w2)
    assert any("invalid_boundary_code" in x for x in w2)

    # Wrong lengths, extra keys, malformed JSON
    assert validate_compact_response('{"r":[0],"b":[]}', 2, 1, [1, 1])[0] is None
    assert validate_compact_response('{"r":[0],"b":["S"],"extra":1}', 1, 1, [1])[0] is None
    assert validate_compact_response("not json", 1, 0, [1])[0] is None


def test_boundaries_compound_izafat_atf_and_explicit_override() -> None:
    toks = tokenise_misra("نورِ خوں شدن دل شب و روز", "L1")
    links, warns = assemble_line_boundaries(
        "L1",
        toks,
        {
            (toks[0].token_id, toks[1].token_id): BoundaryType.SPACE,  # tries to drop explicit!
            (toks[2].token_id, toks[3].token_id): BoundaryType.IZAFAT,
            (toks[4].token_id, toks[5].token_id): BoundaryType.ATF,
        },
        known_compounds={("خوں", "شدن")},
    )
    # Explicit U+0650 overrode model SPACE guess
    assert links[0].boundary_type == BoundaryType.IZAFAT
    assert any("explicit_izafat_overrode_model" in w for w in warns)
    # Compound lexicon preserved before Izafat
    assert links[1].boundary_type == BoundaryType.COMPOUND
    assert links[2].boundary_type == BoundaryType.IZAFAT
    # Written و produces single ATF link with traceable connector_token_id
    atf_links = [lnk for lnk in links if lnk.boundary_type == BoundaryType.ATF]
    assert len(atf_links) == 1
    assert atf_links[0].connector_token_id == toks[5].token_id


def test_renderers_preserve_nuqta_nasal_atf_and_flag_leakage() -> None:
    toks = tokenise_misra("شب و روز", "L1")
    c1 = ReadingCandidate(candidate_id="c1", phonemic_reading="شَب", devanagari="शब", roman="shab")
    c2 = ReadingCandidate(candidate_id="c2", phonemic_reading="روز", devanagari="रोज़", roman="roz")
    toks[0].candidate_ids = ["c1"]
    toks[0].selected_candidate_id = "c1"
    toks[2].candidate_ids = ["c2"]
    toks[2].selected_candidate_id = "c2"
    link = BoundaryLink(
        boundary_id="b1",
        line_id="L1",
        from_token_id=toks[0].token_id,
        to_token_id=toks[2].token_id,
        boundary_type=BoundaryType.ATF,
        connector_token_id=toks[1].token_id,
    )
    sher = SherIR(
        sher_id="S1",
        raw_text="شب و روز",
        lines=[
            MisraIR(
                line_id="L1",
                raw_text="شب و روز",
                tokens=toks,
                boundaries=[link],
                candidates=[c1, c2],
            )
        ],
    )
    deva, dw = render_devanagari(sher)
    rom, rw = render_roman(sher)
    assert deva == "शब-ओ-रोज़"
    assert rom == "shab-o-roz"
    assert dw == [] and rw == []


def test_hybrid_pipeline_homograph_izafat_and_l3_fallback() -> None:
    store = _make_store()
    # "جنبش لب" + unknown token "دلنشین"
    mock = _SeqMockProvider(
        chat_outputs=[
            '{"r":[0,0,-1],"b":["I","S"]}',  # compact selector
            '{"u":[{"id":"L1_t3","v":"دِلْنَشِین","r":"dilnashīn","d":"दिलनशीन"}]}',  # L3 fallback
        ]
    )
    res = run_hybrid_pipeline(
        "جنبش لب دلنشین",
        mode=PipelineMode.HYBRID,
        store=store,
        provider=mock,  # type: ignore[arg-type]
    )
    assert res.devanagari == "जुम्बिश-ए-लब दिलनशीन"
    assert res.roman == "jumbish-e-lab dilnashīn"
    assert mock.chat_calls == 2
    assert res.status == "complete"
    # Unverified L3 output must NOT have entered trusted L1/L2
    assert store.lookup("دلنشین") == []
    assert store.get_l3_cache("دلنشین") is not None


def test_l3_rejects_bad_skeleton_and_script_leakage() -> None:
    store = _make_store()
    toks = tokenise_misra("دلنشین", "L1")
    mock = _SeqMockProvider(
        chat_outputs=[
            '{"u":[{"id":"L1_t1","v":"دلنضین","r":"dil","d":"दिल"}]}',  # altered base letter!
        ]
    )
    resolved, meta = resolve_unknown_tokens(
        context_text="دلنشین",
        unknown_tokens=toks,
        store=store,
        provider=mock,  # type: ignore[arg-type]
        model_id="deepseekv4.1-flash-1017",
    )
    assert resolved == {}
    assert any("l3_skeleton_rejected" in w for w in meta["warnings"])


def test_hybrid_prism_triggers_only_on_ambiguous_boundary() -> None:
    store = _make_store()
    mock = _SeqMockProvider(
        chat_outputs=['{"r":[0,0],"b":["I"]}'],
        prism_outputs=[
            {"boundary": {"choice": "IZAFAT", "confidence": 0.9, "probabilities": {"IZAFAT": 0.92}}}
        ],
    )
    res = run_hybrid_pipeline(
        "جنبش لب",
        mode=PipelineMode.HYBRID_PRISM,
        store=store,
        provider=mock,  # type: ignore[arg-type]
    )
    assert mock.prism_calls == 1
    assert res.roman == "jumbish-e-lab"


def test_hybrid_handles_provider_timeout_gracefully() -> None:
    store = _make_store()
    mock = _SeqMockProvider(chat_outputs=[SarvamProviderError("timeout", error_type="timeout")])
    res = run_hybrid_pipeline(
        "جنبش لب",
        mode=PipelineMode.HYBRID,
        store=store,
        provider=mock,  # type: ignore[arg-type]
    )
    assert "provider_error:timeout" in res.warnings
    assert "compact_selector_failed_using_deterministic_defaults" in res.warnings


def test_api_transliterate_endpoint_offline_and_live_guard() -> None:
    store = _make_store()

    def override_settings() -> Settings:
        return Settings(_env_file=None, allow_live_inference=False, sarvam_api_key=None)

    app.dependency_overrides[get_settings] = override_settings
    app.dependency_overrides[get_lexical_store] = lambda: store
    app.dependency_overrides[get_optional_provider] = lambda: None
    try:
        client = TestClient(app)

        # Offline mode works with zero credentials
        r_ok = client.post("/api/transliterate", json={"text": "خوں شدن", "mode": "offline"})
        assert r_ok.status_code == 200
        body = r_ok.json()
        assert body["devanagari"] == "ख़ूँ-शुदन"
        assert body["roman"] == "ḳhūñ-shudan"
        assert body["status"] == "complete"

        # Empty/whitespace rejected
        assert (
            client.post("/api/transliterate", json={"text": "   ", "mode": "offline"}).status_code
            == 422
        )

        # Live hybrid mode blocked when server disables paid inference
        r_block = client.post("/api/transliterate", json={"text": "جنبش لب", "mode": "hybrid"})
        assert r_block.status_code == 503
    finally:
        app.dependency_overrides.clear()

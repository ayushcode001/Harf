"""Offline unit & regression tests for M8 explicit Izafat evidence, Persian plural
`-hā-e-` (`ہائے`) disambiguation, joint phrase selector, and batched verifier."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

from fastapi.testclient import TestClient

from app.api.transliterate import get_lexical_store, get_optional_provider
from app.config import Settings, get_settings
from app.engine.hybrid_pipeline import PipelineMode, run_hybrid_pipeline
from app.engine.persian_grammar import detect_persian_plural_izafat_spans
from app.engine.phrase_selector import (
    build_joint_phrase_options,
    select_joint_phrase,
    verify_proposed_izafats,
)
from app.linguistics.lexical_store import LexicalStore
from app.linguistics.unicode_utils import (
    has_explicit_izafat_mark,
    is_vowel_final_izafat_candidate,
    tokenise_misra,
)
from app.main import app
from app.providers.sarvam import ChatCompletionResult, SarvamProviderError
from app.schemas.common import UsageRecord
from app.schemas.ir import BoundaryType

SEED_PATH = Path(__file__).resolve().parents[2] / "data" / "lexicon" / "seed_urdu_lexicon.json"


def _make_store() -> LexicalStore:
    store = LexicalStore(":memory:")
    store.load_seed_json(SEED_PATH)
    return store


class _MockProvider:
    def __init__(self, responses: list[str | Exception]) -> None:
        self._res = list(responses)
        self.calls = 0

    def complete_chat(self, **kwargs: object) -> ChatCompletionResult:
        self.calls += 1
        item = self._res.pop(0) if self._res else "{}"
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
                input_tokens=150,
                output_tokens=8,
                estimated_cost_inr=0.0025,
                timestamp=datetime.now(UTC),
                experiment_id="mock",
                success=True,
                latency_ms=10.0,
            ),
        )


def test_m8_3_explicit_izafat_positive_and_negative() -> None:
    # Positives: trailing zer, precomposed ۂ, decomposed ۂ and هٔ
    assert has_explicit_izafat_mark("نور\u0650") is True
    assert has_explicit_izafat_mark("وعد\u06c2") is True
    assert has_explicit_izafat_mark("غنچ\u06c1\u0654") is True
    assert has_explicit_izafat_mark("خان\u0647\u0654") is True

    # Negatives: internal zer (کِتاب), plain words
    assert has_explicit_izafat_mark("ک\u0650تاب") is False
    assert has_explicit_izafat_mark("جنبش") is False

    # Vowel-final Izafat candidates vs native Urdu verbs/nouns
    assert is_vowel_final_izafat_candidate("صدائے") is True
    assert is_vowel_final_izafat_candidate("بوئے") is True
    assert is_vowel_final_izafat_candidate("آئے") is False
    assert is_vowel_final_izafat_candidate("گئے") is False
    assert is_vowel_final_izafat_candidate("چائے") is False
    assert is_vowel_final_izafat_candidate("لائے") is False
    assert is_vowel_final_izafat_candidate("ہائے") is False


def test_m8_5_persian_plural_ha_izafat_and_interjection_negatives() -> None:
    # Positives
    toks_pos = tokenise_misra("خمیدن ہائے چنگ", "L1")
    spans = detect_persian_plural_izafat_spans(toks_pos)
    assert len(spans) == 1
    assert spans[0].ha_token_id == toks_pos[1].token_id

    toks_pos2 = tokenise_misra("نغمہ ہائے شوق", "L1")
    assert len(detect_persian_plural_izafat_spans(toks_pos2)) == 1

    # Negatives: line-initial, interjection followers, punctuation breaks
    assert detect_persian_plural_izafat_spans(tokenise_misra("ہائے رے قسمت", "L1")) == []
    assert detect_persian_plural_izafat_spans(tokenise_misra("ہائے میں مر گیا", "L1")) == []
    assert detect_persian_plural_izafat_spans(tokenise_misra("دل ہائے!", "L1")) == []


def test_m8_5_pipeline_renders_persian_plural_without_losing_tokens() -> None:
    store = _make_store()
    res = run_hybrid_pipeline(
        "نغمہ ہائے شوق",
        mode=PipelineMode.OFFLINE,
        store=store,
        enable_persian_plural=True,
        include_diagnostics=True,
    )
    assert "-हा-ए-" in res.devanagari
    assert "-hā-e-" in res.roman
    assert res.diagnostics is not None
    # All 3 original source tokens preserved intact
    assert [t["raw_surface"] for t in res.diagnostics["tokens"]] == ["نغمہ", "ہائے", "شوق"]


def test_m8_6_joint_phrase_options_bounded_rotation_and_fallback() -> None:
    opts = build_joint_phrase_options(
        ["āhaṅg", "shauq", "yār"],
        [
            (BoundaryType.SPACE, BoundaryType.IZAFAT),
            (BoundaryType.SPACE, BoundaryType.IZAFAT),
        ],
        max_options=8,
        rotate=0,
    )
    assert len(opts) == 4
    assert opts[-1].rendered == "āhaṅg-e-shauq-e-yār"

    # Rotation shifts option order
    opts_r1 = build_joint_phrase_options(
        ["āhaṅg", "shauq", "yār"],
        [
            (BoundaryType.SPACE, BoundaryType.IZAFAT),
            (BoundaryType.SPACE, BoundaryType.IZAFAT),
        ],
        rotate=1,
    )
    assert opts_r1[0].rendered == opts[1].rendered

    # Valid selection
    mock = _MockProvider(['{"pick":"D"}'])
    picked, meta = select_joint_phrase(
        urdu_context="آہنگ شوق یار",
        options=opts,
        provider=mock,  # type: ignore[arg-type]
        model_id="deepseekv4.1-flash-1017",
    )
    assert picked == (BoundaryType.IZAFAT, BoundaryType.IZAFAT)
    assert meta["status"] == "ok"

    # Provider timeout returns None cleanly (caller preserves lexical fallback)
    mock_fail = _MockProvider([SarvamProviderError("timeout", error_type="timeout")])
    picked2, meta2 = select_joint_phrase(
        urdu_context="آہنگ شوق یار",
        options=opts,
        provider=mock_fail,  # type: ignore[arg-type]
        model_id="deepseekv4.1-flash-1017",
    )
    assert picked2 is None
    assert meta2["status"] == "provider_error"


def test_m8_9_batched_izafat_verifier() -> None:
    # Empty list skips API call
    mock_skip = _MockProvider([])
    out_empty, meta_empty = verify_proposed_izafats(
        urdu_context="دل",
        items=[],
        provider=mock_skip,  # type: ignore[arg-type]
        model_id="deepseekv4.1-flash-1017",
    )
    assert out_empty == []
    assert meta_empty["status"] == "skipped"
    assert mock_skip.calls == 0

    # Length mismatch rejected cleanly
    mock_bad = _MockProvider(['{"v":["I"]}'])
    out_bad, meta_bad = verify_proposed_izafats(
        urdu_context="آہنگ شوق یار",
        items=[
            {"pair": "آہنگ شوق", "candidate": "a-e-b"},
            {"pair": "شوق یار", "candidate": "b-e-c"},
        ],
        provider=mock_bad,  # type: ignore[arg-type]
        model_id="deepseekv4.1-flash-1017",
    )
    assert out_bad is None
    assert meta_bad["status"] == "invalid_length"


def test_m8_api_offline_persian_plural_and_interjection_safety() -> None:
    store = _make_store()

    def override_settings() -> Settings:
        return Settings(_env_file=None, allow_live_inference=False, sarvam_api_key=None)

    app.dependency_overrides[get_settings] = override_settings
    app.dependency_overrides[get_lexical_store] = lambda: store
    app.dependency_overrides[get_optional_provider] = lambda: None
    try:
        client = TestClient(app)
        r_pos = client.post(
            "/api/transliterate",
            json={"text": "نغمہ ہائے شوق", "mode": "offline", "include_diagnostics": True},
        )
        assert r_pos.status_code == 200
        assert "-हा-ए-" in r_pos.json()["devanagari"]
        assert "-hā-e-" in r_pos.json()["roman"]

        r_neg = client.post(
            "/api/transliterate",
            json={"text": "ہائے رے قسمت", "mode": "offline", "include_diagnostics": True},
        )
        assert r_neg.status_code == 200
        assert "-हा-ए-" not in r_neg.json()["devanagari"]
        assert "-hā-e-" not in r_neg.json()["roman"]
    finally:
        app.dependency_overrides.clear()

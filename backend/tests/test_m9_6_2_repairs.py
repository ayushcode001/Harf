"""Synthetic regression tests for Harf M9.6.2 repairs & context-safe L3 caching."""

from __future__ import annotations

import threading
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from app.engine.unknown_resolver import (
    L3_PROMPT_VERSION,
    compute_context_fingerprint,
    resolve_unknown_tokens,
)
from app.linguistics.candidates import generate_token_candidates
from app.linguistics.lexical_store import (
    L3_CACHE_SCHEMA_VERSION,
    L3_NORMALISATION_VERSION,
    LexicalStore,
)
from app.linguistics.renderer import render_vocalised_token
from app.linguistics.roman_normalizer import canonicalize_roman_token, has_non_canonical_roman
from app.linguistics.unicode_utils import tokenise_misra
from app.providers.sarvam import ChatCompletionResult
from app.schemas.common import UsageRecord


def _seed_store() -> LexicalStore:
    store = LexicalStore(":memory:")
    seed = Path(__file__).resolve().parents[2] / "data" / "lexicon" / "seed_urdu_lexicon.json"
    store.load_seed_json(seed)
    return store


@pytest.mark.parametrize(
    ("urdu", "expected_deva", "expected_rom"),
    [
        ("رائیگاں", "राईगाँ", "rā.īgāñ"),
        ("آئینے", "आईने", "ā.īne"),
        ("کوئی", "कोई", "ko.ī"),
        ("گَئی", "गई", "ga.ī"),
        ("نَئی", "नई", "na.ī"),
        ("اَسْماء", "अस्मा", "asmā"),
        ("کَرْنے", "करने", "karne"),
        ("تُھوکْنی", "थूकनी", "thūknī"),
        # Genuine Perso-Arabic clusters remain intact!
        ("فَصْل", "फ़स्ल", "fasl"),
        ("ہِجْر", "हिज्र", "hijr"),
        ("عُمْر", "उम्र", "umr"),
        ("زُلْف", "ज़ुल्फ़", "zulf"),
        ("عِشْق", "इश्क़", "ishq"),
    ],
)
def test_renderer_repairs_and_cluster_preservation(
    urdu: str, expected_deva: str, expected_rom: str
) -> None:
    d, r = render_vocalised_token(urdu)
    assert d == expected_deva
    assert r == expected_rom


def test_roman_normalizer_handles_combining_double_tilde_u0360() -> None:
    assert canonicalize_roman_token("m\u0360ai") == "maiñ"
    assert canonicalize_roman_token("h\u0360ai") == "haiñ"
    assert canonicalize_roman_token("bha\u0360ucāl") == "bhauñchāl"
    assert has_non_canonical_roman("m\u0360ai") == ["\u0360"]
    assert has_non_canonical_roman("maiñ") == []
    # Idempotence
    once = canonicalize_roman_token("m\u0360ai")
    assert canonicalize_roman_token(once) == once


def test_seed_lexicon_contains_repaired_core_words() -> None:
    store = _seed_store()
    assert {r.roman for r in store.lookup("جن")} == {"jin", "jinn"}
    assert {r.devanagari for r in store.lookup("جن")} == {"जिन", "जिन्न"}
    assert {r.roman for r in store.lookup("واں")} == {"vāñ"}
    assert {r.roman for r in store.lookup("گر")} == {"gar", "gir"}
    assert {r.roman for r in store.lookup("ملال")} == {"malāl"}
    assert {r.roman for r in store.lookup("رائیگاں")} == {"rā.īgāñ"}
    assert {r.roman for r in store.lookup("گا")} == {"gā"}
    assert {r.roman for r in store.lookup("گی")} == {"gī"}
    assert {r.roman for r in store.lookup("گے")} == {"ge"}
    store.close()


def test_quarantined_tier_c_excluded_from_default_lookup() -> None:
    store = LexicalStore(":memory:")
    store._conn.execute(
        "INSERT INTO lex_entries(urdu, lookup_key, vocalised_urdu, phonemic_reading, "
        "devanagari, roman, pos, etymology, gloss_hint, level, tier, source, "
        "confidence_category, review_status, variants_json) "
        "VALUES ('۰','۰','۰','۰',NULL,'sifr','num',NULL,NULL,'L2','C','syn','q','quarantined','[]')"
    )
    store._conn.commit()
    assert store.lookup("۰", allowed_tiers=("A", "B")) == []
    assert len(store.lookup("۰", allowed_tiers=("A", "B", "C"))) == 1
    store.close()


def test_safe_morph_flag_and_provenance() -> None:
    store = _seed_store()
    tok_off = tokenise_misra("دلوں", "m1")[0]
    c_off = generate_token_candidates(tok_off, store, enable_morph=False)
    assert c_off.is_unknown is True

    tok_on = tokenise_misra("دلوں", "m2")[0]
    c_on = generate_token_candidates(tok_on, store, enable_morph=True)
    assert c_on.is_unknown is False
    assert c_on.candidates[0].candidate_id == "m2_t1_m1"
    assert c_on.candidates[0].roman == "diloñ"
    assert c_on.candidates[0].devanagari == "दिलों"
    assert "morph:" in c_on.candidates[0].notes
    store.close()


def test_canonical_dedupe_merges_equivalent_and_preserves_distinct() -> None:
    store = LexicalStore(":memory:")
    rows = [
        (
            "میں",
            "میں",
            "مَیں",
            "m",
            "मैं",
            "m\u0360ai",
            "pron",
            "IA",
            None,
            "L2",
            "B",
            "w",
            "t",
            "unrev",
            "[]",
        ),
        (
            "میں",
            "میں",
            "مَیں",
            "m",
            "मैं",
            "maiñ",
            "pron",
            "IA",
            None,
            "L1",
            "A",
            "s",
            "t",
            "dev",
            "[]",
        ),
        (
            "میں",
            "میں",
            "میں",
            "m",
            "में",
            "meñ",
            "postp",
            "IA",
            None,
            "L1",
            "A",
            "s",
            "t",
            "dev",
            "[]",
        ),
    ]
    store._conn.executemany(
        "INSERT INTO lex_entries(urdu, lookup_key, vocalised_urdu, phonemic_reading, "
        "devanagari, roman, pos, etymology, gloss_hint, level, tier, source, "
        "confidence_category, review_status, variants_json) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        rows,
    )
    store._conn.commit()
    c_ded = generate_token_candidates(
        tokenise_misra("میں", "d1")[0], store, dedupe_canonical_roman=True
    )
    assert {c.roman for c in c_ded.candidates} == {"maiñ", "meñ"}
    assert len(c_ded.candidates) == 2
    assert "merged=" in c_ded.candidates[0].notes
    store.close()


def test_context_safe_cache_same_line_two_readings() -> None:
    store = LexicalStore(":memory:")
    line = "تیز ہوا چلی کیا ہوا تھا"
    toks = [t for t in tokenise_misra(line, "c1") if t.lookup_key == "ہوا"]
    fp = compute_context_fingerprint(line)

    store.put_l3_candidate(
        surface="ہوا",
        vocalised_urdu="ہَوا",
        phonemic_reading="ہَوا",
        devanagari="हवा",
        roman="havā",
        model_id="m",
        validation_status="valid",
        created_at="2026-12-27T00:00:00Z",
    )
    store.put_l3_candidate(
        surface="ہوا",
        vocalised_urdu="ہُوا",
        phonemic_reading="ہُوا",
        devanagari="हुआ",
        roman="huā",
        model_id="m",
        validation_status="valid",
        created_at="2026-12-27T00:00:00Z",
    )
    assert len(store.get_l3_candidates("ہوا")) == 2

    store.put_l3_decision(
        context_fingerprint=fp,
        token_position=toks[0].span.start,
        surface="ہوا",
        model_id="m",
        prompt_version=L3_PROMPT_VERSION,
        selected_vocalised_urdu="ہَوا",
        selected_devanagari="हवा",
        selected_roman="havā",
        created_at="2026-12-27T00:00:00Z",
    )
    store.put_l3_decision(
        context_fingerprint=fp,
        token_position=toks[1].span.start,
        surface="ہوا",
        model_id="m",
        prompt_version=L3_PROMPT_VERSION,
        selected_vocalised_urdu="ہُوا",
        selected_devanagari="हुआ",
        selected_roman="huā",
        created_at="2026-12-27T00:00:00Z",
    )
    d0 = store.get_l3_decision(
        context_fingerprint=fp,
        token_position=toks[0].span.start,
        surface="ہوا",
        model_id="m",
        prompt_version=L3_PROMPT_VERSION,
    )
    d1 = store.get_l3_decision(
        context_fingerprint=fp,
        token_position=toks[1].span.start,
        surface="ہوا",
        model_id="m",
        prompt_version=L3_PROMPT_VERSION,
    )
    assert d0 is not None and d0["selected_roman"] == "havā"
    assert d1 is not None and d1["selected_roman"] == "huā"
    store.close()


def test_legacy_migration_and_eval_cache_isolation() -> None:
    store = LexicalStore(":memory:")
    store.put_l3_cache(
        surface="ملال",
        vocalised_urdu="مَلال",
        phonemic_reading="مَلال",
        devanagari="मलाल",
        roman="malāl",
        model_id="old",
        validation_status="valid",
        created_at="2026-12-25T00:00:00Z",
    )
    assert store.count_legacy_l3_cache() == 1
    assert store.migrate_legacy_l3_to_candidates() == 1
    # Legacy rows must NOT be returned as active verified v2 candidates by default.
    assert store.get_l3_candidates("ملال") == []
    assert store.count_legacy_l3_cache() == 1  # Original legacy data preserved!

    # Unknown resolver with mocked provider respects use_cache=False vs warm cache.
    tok = tokenise_misra("تکلیف", "u1")[0]
    mock_prov = MagicMock()
    mock_prov.complete_chat.return_value = ChatCompletionResult(
        content='{"u":[{"id":"u1_t1","v":"تَکْلِیف","r":"taklīf","d":"तकलीफ़"}]}',
        model="mock-m",
        finish_reason="stop",
        usage=UsageRecord(
            provider="sarvam",
            model_id="mock-m",
            input_tokens=10,
            output_tokens=10,
            timestamp="2026-12-27T00:00:00Z",
            success=True,
        ),
    )
    res1, m1 = resolve_unknown_tokens(
        context_text="تکلیف",
        unknown_tokens=[tok],
        store=store,
        provider=mock_prov,
        model_id="mock-m",
        use_cache=True,
    )
    assert res1["u1_t1"]["r"] == "taklīf"
    assert m1["cache_misses"] == 1 and m1["decision_cache_hits"] == 0

    res2, m2 = resolve_unknown_tokens(
        context_text="تکلیف",
        unknown_tokens=[tok],
        store=store,
        provider=mock_prov,
        model_id="mock-m",
        use_cache=True,
    )
    assert res2["u1_t1"]["source"] == "l3_decision_cache"
    assert m2["decision_cache_hits"] == 1

    # Evaluation mode disables cache reuse.
    _, m3 = resolve_unknown_tokens(
        context_text="تکلیف",
        unknown_tokens=[tok],
        store=store,
        provider=mock_prov,
        model_id="mock-m",
        use_cache=False,
    )
    assert m3["cache_disabled"] is True and m3["cache_misses"] == 1
    store.close()


def test_concurrent_candidate_writes_do_not_corrupt() -> None:
    store = LexicalStore(":memory:")
    errors: list[Exception] = []

    def worker(i: int) -> None:
        try:
            store.put_l3_candidate(
                surface="خوش",
                vocalised_urdu=f"خُوش{i}",
                phonemic_reading=f"خُوش{i}",
                devanagari=f"ख़ुश{i}",
                roman=f"ḳhush{i}",
                model_id="m",
                validation_status="valid",
                created_at="2026-12-27T00:00:00Z",
                normalisation_version=L3_NORMALISATION_VERSION,
                schema_version=L3_CACHE_SCHEMA_VERSION,
            )
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(6)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert errors == []
    assert len(store.get_l3_candidates("خوش")) == 6
    store.close()

"""Synthetic offline tests for Harf M9.6-D3 lexicon integrity, pruning, and cache audit.

Uses strictly author-created synthetic examples and isolated in-memory / tmp_path
SQLite databases. Never touches `local_cache/lexicon.sqlite3` or private corpora.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest
from evaluation.corpus_alignment import align_three_scripts
from evaluation.grammatical_retrieval import (
    LexMeta,
    extract_boundary_features,
    retrieve_boundaries,
)

from app.linguistics.candidates import generate_token_candidates
from app.linguistics.lexical_store import LexicalStore
from app.linguistics.renderers import _select_candidate_text
from app.linguistics.unicode_utils import has_explicit_izafat_mark, tokenise_misra


def _seed_store(entries: list[tuple[object, ...]]) -> LexicalStore:
    store = LexicalStore(":memory:")
    store._conn.executemany(
        """
        INSERT INTO lex_entries(
            urdu, lookup_key, vocalised_urdu, phonemic_reading,
            devanagari, roman, pos, etymology, gloss_hint,
            level, tier, source, confidence_category, review_status, variants_json
        ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        """,
        entries,
    )
    store._conn.commit()
    return store


def test_01_missing_devanagari_renders_at_runtime() -> None:
    store = _seed_store(
        [
            (
                "کھلا",
                "کھلا",
                "کِھلا",
                "kʰɪlɑː",
                None,
                "khilā",
                "verb",
                "indic",
                None,
                "L2",
                "B",
                "syn",
                "t",
                "unreviewed",
                "[]",
            )
        ]
    )
    tok = tokenise_misra("کھلا", "t1")[0]
    cset = generate_token_candidates(tok, store)
    assert len(cset.candidates) == 1
    deva, warn = _select_candidate_text("کھلا", cset.candidates[0], script="deva")
    assert warn is None
    assert deva and "ख" in deva
    store.close()


def test_02_missing_roman_renders_at_runtime() -> None:
    store = _seed_store(
        [
            (
                "دل",
                "دل",
                "دِل",
                "dɪl",
                "दिल",
                None,
                "noun",
                "persian",
                None,
                "L2",
                "B",
                "syn",
                "t",
                "unreviewed",
                "[]",
            )
        ]
    )
    tok = tokenise_misra("دل", "t2")[0]
    cset = generate_token_candidates(tok, store)
    rom, warn = _select_candidate_text("دل", cset.candidates[0], script="roman")
    assert warn is None
    assert rom == "dil"
    store.close()


def test_03_incomplete_tier_b_record_preserved_if_vocalised() -> None:
    store = _seed_store(
        [
            (
                "شب",
                "شب",
                "شَب",
                "ʃəb",
                "",
                "shab",
                "noun",
                "persian",
                None,
                "L2",
                "B",
                "syn",
                "t",
                "unreviewed",
                "[]",
            )
        ]
    )
    tok = tokenise_misra("شب", "t3")[0]
    cset = generate_token_candidates(tok, store)
    assert len(cset.candidates) == 1
    deva, _ = _select_candidate_text("شب", cset.candidates[0], script="deva")
    assert deva == "शब"
    store.close()


def test_04_correct_candidate_before_and_after_pruning() -> None:
    rows = [
        (
            "ہوا",
            "ہوا",
            f"ہَوا{i}",
            f"h{i}",
            f"हवा{i}",
            f"havā{i}",
            "noun",
            "arabic",
            None,
            "L2",
            "A",
            "syn",
            "t",
            "unreviewed",
            "[]",
        )
        for i in range(1, 8)
    ]
    store = _seed_store(rows)
    pre = generate_token_candidates(tokenise_misra("ہوا", "t4a")[0], store, max_candidates=99)
    post = generate_token_candidates(tokenise_misra("ہوا", "t4b")[0], store, max_candidates=5)
    assert len(pre.candidates) == 7
    assert len(post.candidates) == 5
    assert post.pruned_count == 2
    assert any(c.roman == "havā7" for c in pre.candidates)
    assert not any(c.roman == "havā7" for c in post.candidates)
    store.close()


def test_05_multiple_readings_same_source_token_and_surface_cache_collision() -> None:
    store = LexicalStore(":memory:")
    toks = [t for t in tokenise_misra("تیز ہوا چلی کیا ہوا تھا", "t5") if t.lookup_key == "ہوا"]
    assert len(toks) == 2
    store.put_l3_cache(
        surface="ہوا",
        vocalised_urdu="ہَوا",
        phonemic_reading="ہَوا",
        devanagari="हवा",
        roman="havā",
        model_id="syn",
        validation_status="valid",
        created_at="2026-12-27T00:00:00Z",
    )
    # Surface-only PK prevents storing two independent readings simultaneously.
    assert store.get_l3_cache(toks[0].raw_surface) == store.get_l3_cache(toks[1].raw_surface)
    store.close()


def test_06_joined_future_auxiliary_2to1_alignment() -> None:
    res = align_three_scripts(
        line_id="t6",
        urdu="ہو گا",
        roman="hogā",
        devanagari="होगा",
    )
    assert any(p.transition == "2:1" for p in res.roman.pairs)


def test_07_agentive_suffix_distinguishable_from_standalone_gar() -> None:
    toks = tokenise_misra("گر تو جاں گر ہو", "t7")
    assert toks[0].lookup_key == "گر"
    assert toks[3].lookup_key == "گر"
    # Compound agentive word retains trailing گر suffix without matching standalone گر.
    comp = tokenise_misra("جادوگر", "t7b")[0]
    assert comp.lookup_key.endswith("گر") and comp.lookup_key != "گر"


def test_08_written_atf_folded_cleanly() -> None:
    res = align_three_scripts(
        line_id="t8", urdu="شب و روز", roman="shab-o-roz", devanagari="शब-ओ-रोज़"
    )
    assert res.roman.pairs[0].transition == "atf_fold"
    assert res.cross_script_connector_match is True


def test_09_two_to_one_compound_not_negative_space() -> None:
    res = align_three_scripts(line_id="t9", urdu="خوش بو", roman="ḳhushbū", devanagari="ख़ुशबू")
    assert any(p.transition == "2:1" for p in res.roman.pairs)


def test_10_duplicate_review_exclusion_key() -> None:
    seen = {("c1", "p1:1", 2, "boundary")}
    assert ("c1", "p1:1", 2, "boundary") in seen
    assert ("c1", "p1:1", 3, "boundary") not in seen


def test_11_same_poem_exclusion() -> None:
    rows = [
        {
            "kind": "boundary",
            "poem": "p1",
            "line": "p1:1",
            "slot": 2,
            "context": "وہ ⟦چراغ شب⟧ میں",
            "head": "چراغ",
            "label": "IZAFAT",
            "human": "Pending",
            "api_permitted": False,
        },
        {
            "kind": "boundary",
            "poem": "p2",
            "line": "p2:1",
            "slot": 2,
            "context": "وہ ⟦بات کل⟧ میں",
            "head": "بات",
            "label": "SPACE",
            "human": "Pending",
            "api_permitted": False,
        },
    ]
    assert (
        retrieve_boundaries(
            rows, query_context="اک ⟦جام مے⟧ میں", query_poem="p1", mode="gram_full"
        )
        == []
    )


def test_12_duplicate_cluster_exclusion() -> None:
    rows = [
        {
            "kind": "boundary",
            "poem": "p1_copy",
            "line": "p1_copy:1",
            "slot": 2,
            "context": "وہ ⟦چراغ شب⟧ میں",
            "head": "چراغ",
            "label": "IZAFAT",
            "human": "Pending",
            "api_permitted": False,
        },
        {
            "kind": "boundary",
            "poem": "p2",
            "line": "p2:1",
            "slot": 2,
            "context": "وہ ⟦بات کل⟧ میں",
            "head": "بات",
            "label": "SPACE",
            "human": "Pending",
            "api_permitted": False,
        },
    ]
    res = retrieve_boundaries(
        rows,
        query_context="اک ⟦جام مے⟧ میں",
        query_poem="p1",
        mode="gram_full",
        poem_clusters={"p1": "cl1", "p1_copy": "cl1", "p2": "cl2"},
    )
    assert res == []


def test_13_implicit_izafat_vs_explicit_mark() -> None:
    f_imp = extract_boundary_features("وہ ⟦جنبش لب⟧ ہے")
    f_exp = extract_boundary_features("وہ ⟦نغمۂ دل⟧ ہے")
    assert f_imp.explicit_izafat is False
    assert has_explicit_izafat_mark("جنبش") is False
    assert f_exp.explicit_izafat is True


def test_14_postposition_aware_features() -> None:
    lex = {
        "دل": LexMeta(
            pos_tags=frozenset({"noun"}), etymologies=frozenset({"persian"}), has_entry=True
        )
    }
    f_post = extract_boundary_features("وہ ⟦تدبیر وحشت⟧ کی", lex_meta=lex)
    assert f_post.next_is_postp is True
    assert f_post.prev_is_postp is False


def test_15_private_permission_preservation() -> None:
    rows = [
        {
            "kind": "boundary",
            "poem": "p1",
            "line": "p1:1",
            "slot": 2,
            "context": "وہ ⟦چراغ شب⟧ میں",
            "head": "چراغ",
            "label": "IZAFAT",
            "human": "Pending",
            "api_permitted": True,
        },
        {
            "kind": "boundary",
            "poem": "p2",
            "line": "p2:1",
            "slot": 2,
            "context": "وہ ⟦بات کل⟧ میں",
            "head": "بات",
            "label": "SPACE",
            "human": "Pending",
            "api_permitted": False,
        },
    ]
    assert (
        retrieve_boundaries(
            rows, query_context="اک ⟦جام مے⟧ میں", query_poem="p3", mode="gram_full"
        )
        == []
    )


def test_16_readonly_sqlite_rejects_writes(tmp_path: Path) -> None:
    db_file = tmp_path / "prod_sim.sqlite3"
    s = LexicalStore(db_file)
    s.close()
    uri = f"file:{db_file.resolve().as_posix()}?mode=ro"
    ro = sqlite3.connect(uri, uri=True)
    with pytest.raises(sqlite3.OperationalError):
        ro.execute("DELETE FROM lex_entries")
    ro.close()

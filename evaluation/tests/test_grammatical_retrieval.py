"""Synthetic offline tests for Harf M9.6-D2 grammatical similarity retrieval.

Uses strictly author-created synthetic examples (zero private Rekhta excerpts).
"""

from __future__ import annotations

import pytest
from evaluation.grammatical_retrieval import (
    LexMeta,
    extract_boundary_features,
    grammatical_similarity,
    retrieve_boundaries,
)


def _brow(
    poem: str,
    line: str,
    slot: int,
    ctx: str,
    head: str,
    label: str,
    *,
    human: str = "Pending",
    api_permitted: bool = False,
) -> dict[str, object]:
    return {
        "kind": "boundary",
        "poem": poem,
        "line": line,
        "slot": slot,
        "line_len": 6,
        "context": ctx,
        "head": head,
        "label": label,
        "human": human,
        "api_permitted": api_permitted,
    }


def test_exact_head_abstains_on_unseen_head() -> None:
    rows = [
        _brow("p1", "p1:1", 2, "وہ ⟦چراغ شب⟧ ہے", "چراغ", "IZAFAT"),
        _brow("p2", "p2:1", 2, "یہ ⟦رات دن⟧ ہے", "رات", "SPACE"),
    ]
    res = retrieve_boundaries(
        rows,
        query_context="اک ⟦جام مے⟧ تھا",
        query_poem="p3",
        mode="exact_head",
    )
    assert res == []


def test_grammatical_retrieval_finds_balanced_contrast_across_heads() -> None:
    rows = [
        _brow("p1", "p1:1", 2, "وہ ⟦چراغ شب⟧ میں", "چراغ", "IZAFAT"),
        _brow("p2", "p2:1", 2, "یہ ⟦درد دل⟧ سے", "درد", "IZAFAT"),
        _brow("p3", "p3:1", 2, "وہ ⟦بات کل⟧ کی", "بات", "SPACE"),
        _brow("p4", "p4:1", 2, "یہ ⟦شام گھر⟧ میں", "شام", "SPACE"),
    ]
    res = retrieve_boundaries(
        rows,
        query_context="اک ⟦جام مے⟧ میں",
        query_poem="p5",
        mode="gram_full",
        query_slot=2,
        query_line_len=6,
        limit=4,
    )
    assert len(res) == 4
    assert {r["label"] for r in res} == {"IZAFAT", "SPACE"}
    assert all(r["poem"] != "p5" for r in res)


def test_duplicate_cluster_exclusion_blocks_near_dup_poem() -> None:
    rows = [
        _brow("p1_dup", "p1_dup:1", 2, "وہ ⟦چراغ شب⟧ میں", "چراغ", "IZAFAT"),
        _brow("p2", "p2:1", 2, "یہ ⟦بات کل⟧ کی", "بات", "SPACE"),
    ]
    clusters = {"p1": "c1", "p1_dup": "c1", "p2": "c2"}
    res = retrieve_boundaries(
        rows,
        query_context="اک ⟦جام مے⟧ میں",
        query_poem="p1",
        mode="gram_full",
        poem_clusters=clusters,
    )
    # Only SPACE survives cluster exclusion -> must abstain (< 2 labels).
    assert res == []


def test_allowed_poems_enforces_bank_partition() -> None:
    rows = [
        _brow("dev_p", "dev_p:1", 2, "وہ ⟦چراغ شب⟧ میں", "چراغ", "IZAFAT"),
        _brow("bank_p", "bank_p:1", 2, "یہ ⟦بات کل⟧ کی", "بات", "SPACE"),
    ]
    res = retrieve_boundaries(
        rows,
        query_context="اک ⟦جام مے⟧ میں",
        query_poem="q_p",
        mode="gram_full",
        allowed_poems={"bank_p"},
    )
    assert res == []


def test_explicit_marks_and_lexicon_meta_affect_similarity() -> None:
    lex_meta = {
        "نغمہ": LexMeta(
            pos_tags=frozenset({"noun"}), etymologies=frozenset({"persian"}), has_entry=True
        ),
        "دل": LexMeta(
            pos_tags=frozenset({"noun"}), etymologies=frozenset({"persian"}), has_entry=True
        ),
    }
    q = extract_boundary_features("وہ ⟦نغمۂ دل⟧ ہے", slot=2, line_len=5, lex_meta=lex_meta)
    c_match = extract_boundary_features("یہ ⟦جلوۂ دل⟧ ہے", slot=2, line_len=5, lex_meta=lex_meta)
    c_diff = extract_boundary_features("وہ ⟦بات گھر⟧ کی", slot=4, line_len=5, lex_meta=lex_meta)
    s_match, brk_match = grammatical_similarity(q, c_match, use_lexicon_meta=True)
    s_diff, _ = grammatical_similarity(q, c_diff, use_lexicon_meta=True)
    assert q.explicit_izafat is True
    assert brk_match["explicit_izafat"] > 0
    assert s_match > s_diff


def test_api_permitted_and_rejected_rows_excluded() -> None:
    rows = [
        _brow("p1", "p1:1", 2, "وہ ⟦چراغ شب⟧ ہے", "چراغ", "IZAFAT", api_permitted=True),
        _brow("p2", "p2:1", 2, "یہ ⟦بات کل⟧ ہے", "بات", "SPACE", human="Reject"),
    ]
    assert (
        retrieve_boundaries(rows, query_context="اک ⟦جام مے⟧ ہے", query_poem="p3", mode="gram_full")
        == []
    )


def test_empty_poem_id_and_invalid_span_raise() -> None:
    with pytest.raises(ValueError):
        retrieve_boundaries([], query_context="⟦الف ب⟧", query_poem="", mode="gram_full")
    with pytest.raises(ValueError):
        retrieve_boundaries([], query_context="⟦الف⟧", query_poem="p1", mode="gram_full")

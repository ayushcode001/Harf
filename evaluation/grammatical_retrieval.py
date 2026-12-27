"""Offline grammatical similarity retrieval for Harf M9.6-D2 (evaluation-only).

Compares exact-head boundary retrieval (from `scripts/harf_memory/harf_memory.py`)
against interpretable, feature-based grammatical similarity retrieval under strict
poem-level, near-duplicate-cluster, and split-partition leakage guards.

Constraints:
  - 100% offline: zero LLM calls, zero network calls, zero production writes.
  - Zero fabricated probabilities: similarity scores are transparent weighted sums.
  - Retrieval coverage != linguistic accuracy (always reported separately).
"""

from __future__ import annotations

import re
import unicodedata
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import Literal

from app.linguistics.unicode_utils import (
    has_explicit_izafat_mark,
    is_persian_plural_izafat_token,
    is_vowel_final_izafat_candidate,
    normalise_lookup_key,
)

POSTPOSITIONS = frozenset({"کا", "کی", "کے", "کو", "میں", "سے", "پر", "نے", "تک", "پہ", "بھی"})
AUX_VERBS = frozenset(
    {"ہے", "ہیں", "تھا", "تھی", "تھے", "ہو", "ہوں", "گیا", "گئی", "گئے", "ہوا", "ہوئی", "ہوئے"}
)
PERSIAN_PREFIXES = ("بد", "نا", "بے", "خوش", "ہم", "با", "لا", "کم", "ہر", "نیک", "پر")
PERSIAN_SUFFIXES = (
    "دار",
    "مند",
    "گار",
    "ستان",
    "خانہ",
    "گاہ",
    "شدہ",
    "زدہ",
    "ناک",
    "وار",
    "آور",
    "کدہ",
    "پناہ",
    "نواز",
    "بخش",
)
PUNCT_CHARS = frozenset("،؛؟.,!?:;—–()[]{}")

_SPAN_RE = re.compile(r"([^⟦⟧]*)⟦([^⟦⟧]+)⟧([^⟦⟧]*)")


@dataclass(frozen=True)
class LexMeta:
    """Coarse read-only lexical metadata for one Urdu lookup key."""

    pos_tags: frozenset[str] = frozenset()
    etymologies: frozenset[str] = frozenset()
    has_entry: bool = False


@dataclass(frozen=True)
class GrammaticalFeatures:
    """Interpretable grammatical & orthographic features of a 2-token boundary span."""

    left_raw: str
    right_raw: str
    left_key: str
    right_key: str
    explicit_izafat: bool
    vowel_final_candidate: bool
    persian_plural_haye: bool
    left_ending: Literal["silent_he", "vowel_final", "noon_ghunna", "consonant_final"]
    left_pos: frozenset[str]
    right_pos: frozenset[str]
    left_etym: frozenset[str]
    right_etym: frozenset[str]
    left_compound_affix: bool
    right_compound_affix: bool
    prev_is_postp: bool
    next_is_postp: bool
    next_is_aux: bool
    prev_is_atf: bool
    next_is_atf: bool
    has_adjacent_punct: bool
    position_bucket: Literal["line_initial", "line_medial", "line_final", "unknown"]
    left_in_lex: bool
    right_in_lex: bool


def _norm_nfc(text: str) -> str:
    return unicodedata.normalize("NFC", text.strip())


def _letter_key(text: str) -> str:
    return "".join(
        c
        for c in _norm_nfc(text).replace("ۂ", "ہ")
        if unicodedata.category(c).startswith("L") and c != "ـ"
    )


def parse_marked_context(context: str) -> tuple[list[str], list[str], list[str]]:
    """Parse `left ⟦span⟧ right` into raw NFC surface token lists (preserves marks)."""
    m = _SPAN_RE.fullmatch(context.strip())
    if not m:
        raise ValueError("Expected exactly one marked span: ⟦...⟧")
    left, span, right = m.groups()
    return (
        [_norm_nfc(w) for w in left.split() if w.strip()],
        [_norm_nfc(w) for w in span.split() if w.strip()],
        [_norm_nfc(w) for w in right.split() if w.strip()],
    )


def window_signature(context: str) -> tuple[str, ...]:
    """Letter-only normalised signature for near-duplicate window filtering."""
    left, span, right = parse_marked_context(context)
    toks = left[-2:] + span + right[:2]
    return tuple(k for w in toks if (k := _letter_key(w)))


def _ending_class(
    raw: str,
) -> Literal["silent_he", "vowel_final", "noon_ghunna", "consonant_final"]:
    cleaned = _norm_nfc(raw).strip("،؛؟.,!?:;\"'")
    if cleaned.endswith(("ۂ", "ۂ", "هٔ", "ہ", "ه")):
        return "silent_he"
    if cleaned.endswith(("ں", "\u0658")):
        return "noon_ghunna"
    if cleaned.endswith(("ا", "آ", "ی", "ے", "و", "ؤ")):
        return "vowel_final"
    return "consonant_final"


def _has_persian_affix(lookup_key: str) -> bool:
    if len(lookup_key) < 4:
        return False
    return any(lookup_key.startswith(p) for p in PERSIAN_PREFIXES) or any(
        lookup_key.endswith(s) for s in PERSIAN_SUFFIXES
    )


def _strip_punct_key(tok: str) -> str:
    return normalise_lookup_key(tok.strip("،؛؟.,!?:;\"'"))


def extract_boundary_features(
    context: str,
    *,
    slot: int | None = None,
    line_len: int | None = None,
    lex_meta: Mapping[str, LexMeta] | None = None,
) -> GrammaticalFeatures:
    """Extract interpretable grammatical features for a 2-word boundary span."""
    left_ctx, span, right_ctx = parse_marked_context(context)
    if len(span) != 2:
        raise ValueError(f"Expected 2-token boundary span, got {len(span)}")
    l_raw, r_raw = span[0], span[1]
    l_key = _strip_punct_key(l_raw)
    r_key = _strip_punct_key(r_raw)

    l_meta = lex_meta.get(l_key, LexMeta()) if lex_meta else LexMeta()
    r_meta = lex_meta.get(r_key, LexMeta()) if lex_meta else LexMeta()

    prev_tok = left_ctx[-1] if left_ctx else ""
    next_tok = right_ctx[0] if right_ctx else ""
    prev_k = _strip_punct_key(prev_tok) if prev_tok else ""
    next_k = _strip_punct_key(next_tok) if next_tok else ""

    if slot is not None and line_len is not None and line_len >= 2:
        if slot == 1:
            pos_bucket: Literal["line_initial", "line_medial", "line_final", "unknown"] = (
                "line_initial"
            )
        elif slot + 1 >= line_len:
            pos_bucket = "line_final"
        else:
            pos_bucket = "line_medial"
    else:
        pos_bucket = "unknown"

    has_punct = any(ch in PUNCT_CHARS for ch in (prev_tok + next_tok))

    return GrammaticalFeatures(
        left_raw=l_raw,
        right_raw=r_raw,
        left_key=l_key,
        right_key=r_key,
        explicit_izafat=has_explicit_izafat_mark(l_raw),
        vowel_final_candidate=is_vowel_final_izafat_candidate(l_raw),
        persian_plural_haye=is_persian_plural_izafat_token(r_raw),
        left_ending=_ending_class(l_raw),
        left_pos=l_meta.pos_tags,
        right_pos=r_meta.pos_tags,
        left_etym=l_meta.etymologies,
        right_etym=r_meta.etymologies,
        left_compound_affix=_has_persian_affix(l_key),
        right_compound_affix=_has_persian_affix(r_key),
        prev_is_postp=prev_k in POSTPOSITIONS,
        next_is_postp=next_k in POSTPOSITIONS,
        next_is_aux=next_k in AUX_VERBS,
        prev_is_atf=(prev_k == "و"),
        next_is_atf=(next_k == "و"),
        has_adjacent_punct=has_punct,
        position_bucket=pos_bucket,
        left_in_lex=l_meta.has_entry,
        right_in_lex=r_meta.has_entry,
    )


def _jaccard(a: frozenset[str], b: frozenset[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def grammatical_similarity(
    q: GrammaticalFeatures,
    c: GrammaticalFeatures,
    *,
    use_lexicon_meta: bool = True,
) -> tuple[float, dict[str, float]]:
    """Compute interpretable weighted similarity between two boundary spans."""
    parts: dict[str, float] = {}
    # 1. Explicit orthographic cues (highest reliability).
    parts["explicit_izafat"] = 2.5 if q.explicit_izafat == c.explicit_izafat else 0.0
    parts["persian_plural"] = 2.5 if q.persian_plural_haye and c.persian_plural_haye else 0.0
    parts["vowel_final"] = 1.0 if q.vowel_final_candidate == c.vowel_final_candidate else 0.0
    parts["left_ending"] = 1.0 if q.left_ending == c.left_ending else 0.0

    # 2. Local syntactic context (postpositions, aux verbs, Atf, punctuation).
    parts["next_postp"] = 1.8 if q.next_is_postp == c.next_is_postp else 0.0
    parts["prev_postp"] = 1.0 if q.prev_is_postp == c.prev_is_postp else 0.0
    parts["next_aux"] = 1.6 if q.next_is_aux == c.next_is_aux else 0.0
    parts["adj_atf"] = (
        0.8 if (q.prev_is_atf == c.prev_is_atf and q.next_is_atf == c.next_is_atf) else 0.0
    )
    parts["adj_punct"] = 0.4 if q.has_adjacent_punct == c.has_adjacent_punct else 0.0

    # 3. Line position & Persian compound affix cues.
    if q.position_bucket != "unknown" and c.position_bucket != "unknown":
        parts["position"] = 0.8 if q.position_bucket == c.position_bucket else 0.0
    else:
        parts["position"] = 0.0
    parts["compound_affix"] = (
        0.7
        if (
            q.left_compound_affix == c.left_compound_affix
            and q.right_compound_affix == c.right_compound_affix
        )
        else 0.0
    )

    # 4. Optional read-only lexicon POS & etymology evidence.
    if use_lexicon_meta:
        parts["pos_left"] = round(1.5 * _jaccard(q.left_pos, c.left_pos), 4)
        parts["pos_right"] = round(1.2 * _jaccard(q.right_pos, c.right_pos), 4)
        parts["etym_left"] = round(1.5 * _jaccard(q.left_etym, c.left_etym), 4)
        parts["etym_right"] = round(1.0 * _jaccard(q.right_etym, c.right_etym), 4)
    else:
        parts["pos_left"] = 0.0
        parts["pos_right"] = 0.0
        parts["etym_left"] = 0.0
        parts["etym_right"] = 0.0

    return round(sum(parts.values()), 4), parts


def retrieve_boundaries(
    rows: Sequence[Mapping[str, object]],
    *,
    query_context: str,
    query_poem: str,
    mode: Literal["exact_head", "gram_full", "gram_no_lex"],
    query_slot: int | None = None,
    query_line_len: int | None = None,
    limit: int = 4,
    min_score: float = 0.0,
    max_per_head: int = 1,
    poem_clusters: Mapping[str, str] | None = None,
    allowed_poems: set[str] | None = None,
    lex_meta: Mapping[str, LexMeta] | None = None,
) -> list[dict[str, object]]:
    """Retrieve label-balanced contrasting boundary examples without poem/cluster leakage."""
    if not query_poem.strip():
        raise ValueError("A non-empty query_poem ID is required")
    if not (2 <= limit <= 6):
        raise ValueError("limit must be between 2 and 6")

    q_sig = window_signature(query_context)
    _, q_span, _ = parse_marked_context(query_context)
    if len(q_span) != 2:
        raise ValueError("Boundary query must mark exactly 2 words")
    q_head = _letter_key(q_span[0])
    q_cluster = poem_clusters.get(query_poem, query_poem) if poem_clusters else query_poem
    use_lex = mode == "gram_full"
    q_feat = extract_boundary_features(
        query_context, slot=query_slot, line_len=query_line_len, lex_meta=lex_meta
    )

    groups: dict[str, list[tuple[float, dict[str, object]]]] = defaultdict(list)
    for row in rows:
        if row.get("kind") != "boundary":
            continue
        if row.get("api_permitted") is not False:
            continue
        if row.get("human") not in ("Pending", "Accept"):
            continue
        c_poem = str(row.get("poem") or "")
        if not c_poem or c_poem == query_poem:
            continue
        if allowed_poems is not None and c_poem not in allowed_poems:
            continue
        c_cluster = poem_clusters.get(c_poem, c_poem) if poem_clusters else c_poem
        if c_cluster == q_cluster:
            continue
        if mode == "exact_head" and str(row.get("head") or "") != q_head:
            continue

        c_ctx = str(row.get("context") or "")
        c_sig = window_signature(c_ctx)
        if q_sig == c_sig or SequenceMatcher(None, q_sig, c_sig, autojunk=False).ratio() >= 0.9:
            continue

        if mode == "exact_head":
            score = 1.0
        else:
            c_slot = int(row["slot"]) if row.get("slot") is not None else None
            c_len = int(row["line_len"]) if row.get("line_len") is not None else None
            c_feat = extract_boundary_features(
                c_ctx, slot=c_slot, line_len=c_len, lex_meta=lex_meta
            )
            score, _ = grammatical_similarity(q_feat, c_feat, use_lexicon_meta=use_lex)
            if score < min_score:
                continue

        groups[str(row["label"])].append((score, dict(row)))

    if len(groups) < 2:
        return []

    for pool in groups.values():
        pool.sort(
            key=lambda item: (-item[0], str(item[1].get("line", "")), int(item[1].get("slot", 0)))
        )

    selected: list[dict[str, object]] = []
    seen_sigs: set[tuple[str, ...]] = set()
    head_counts: dict[str, int] = defaultdict(int)
    seen_clusters: set[str] = set()

    # Round-robin across sorted labels to guarantee balanced contrast.
    labels = sorted(groups)
    max_depth = max(len(groups[lb]) for lb in labels)
    for depth in range(max_depth):
        for lb in labels:
            pool = groups[lb]
            if depth >= len(pool):
                continue
            score, item = pool[depth]
            sig = window_signature(str(item["context"]))
            h = str(item.get("head", ""))
            cl = (
                poem_clusters.get(str(item["poem"]), str(item["poem"]))
                if poem_clusters
                else str(item["poem"])
            )
            if sig in seen_sigs or cl in seen_clusters:
                continue
            if mode != "exact_head" and head_counts[h] >= max_per_head:
                continue
            enriched = dict(item)
            enriched["_similarity"] = score
            selected.append(enriched)
            seen_sigs.add(sig)
            seen_clusters.add(cl)
            head_counts[h] += 1
            if len(selected) >= limit:
                break
        if len(selected) >= limit:
            break

    return selected if len({str(e["label"]) for e in selected}) >= 2 else []

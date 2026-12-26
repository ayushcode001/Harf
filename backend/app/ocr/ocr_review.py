"""Non-destructive OCR diagnostics: word-boundary suggestions, dot confusions & Radif check.

Never silently mutates raw OCR text. All outputs carry explicit evidence and remain
advisory suggestions for human review before transliteration.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

from app.linguistics.lexical_store import LexicalStore

# Urdu minimal-dot / visual-similarity letter groups (rasm equivalence classes).
_DOT_CONFUSION_GROUPS: tuple[str, ...] = (
    "بپتٹث",
    "جچحخ",
    "دڈذ",
    "رڑزژ",
    "سش",
    "صض",
    "طظ",
    "عغ",
    "فق",
    "کگ",
)
_CHAR_TO_GROUP: dict[str, str] = {ch: group for group in _DOT_CONFUSION_GROUPS for ch in group}


@dataclass(frozen=True)
class BoundarySuggestion:
    """Advisory re-segmentation suggestion backed by lexical lookup evidence."""

    line_index: int
    token_index: int
    original_pair: tuple[str, str]
    suggested_pair: tuple[str, str]
    shift: int
    evidence: str


@dataclass(frozen=True)
class DotConfusionFlag:
    """Advisory flag when a single-dot substitution produces another known Urdu word."""

    line_index: int
    token_index: int
    surface: str
    alternatives: list[str]
    evidence: str


@dataclass(frozen=True)
class RadifConsistencyReport:
    """Optional repeated line-ending report for ghazal pages (advisory only)."""

    detected_radif: str | None
    matching_line_indices: list[int]
    total_poetic_lines: int
    coverage_ratio: float
    inconsistent_endings: list[tuple[int, str]]


def _is_known_word(word: str, store: LexicalStore) -> bool:
    if not word:
        return False
    return bool(store.lookup(word, allowed_tiers=("A", "B")))


def suggest_word_boundary_fixes(
    lines: list[str],
    store: LexicalStore,
    *,
    max_shift: int = 2,
) -> list[BoundarySuggestion]:
    """Suggest adjacent-pair split shifts when one token is OOV and shift hits known words.

    Example (general rule, no hardcoding): `جوا رخزاں` -> `جوار خزاں` when shifting `ر`
    left turns two tokens containing an OOV into two known dictionary entries.
    """
    suggestions: list[BoundarySuggestion] = []
    for line_idx, line in enumerate(lines):
        words = line.split()
        for tok_idx in range(len(words) - 1):
            a, b = words[tok_idx], words[tok_idx + 1]
            if not a or not b:
                continue
            a_known = _is_known_word(a, store)
            b_known = _is_known_word(b, store)
            if a_known and b_known:
                continue

            # Try shifting 1..max_shift characters across the boundary.
            best: BoundarySuggestion | None = None
            for shift in range(1, max_shift + 1):
                # Shift left: move prefix of b to end of a.
                if len(b) > shift:
                    new_a = a + b[:shift]
                    new_b = b[shift:]
                    if _is_known_word(new_a, store) and _is_known_word(new_b, store):
                        best = BoundarySuggestion(
                            line_index=line_idx,
                            token_index=tok_idx,
                            original_pair=(a, b),
                            suggested_pair=(new_a, new_b),
                            shift=-shift,
                            evidence="both_shifted_tokens_in_lexicon",
                        )
                        break
                # Shift right: move suffix of a to start of b.
                if len(a) > shift:
                    new_a = a[:-shift]
                    new_b = a[-shift:] + b
                    if _is_known_word(new_a, store) and _is_known_word(new_b, store):
                        best = BoundarySuggestion(
                            line_index=line_idx,
                            token_index=tok_idx,
                            original_pair=(a, b),
                            suggested_pair=(new_a, new_b),
                            shift=shift,
                            evidence="both_shifted_tokens_in_lexicon",
                        )
                        break
            if best is not None:
                suggestions.append(best)
    return suggestions


def flag_dot_confusion_candidates(
    lines: list[str],
    store: LexicalStore,
    *,
    max_alternatives: int = 3,
) -> list[DotConfusionFlag]:
    """Flag tokens that differ by one minimal-dot consonant from another lexical entry.

    Strictly advisory: legitimate words (like `بجا`) also have dot-neighbors (`بچا`),
    so this NEVER auto-replaces text — it highlights review candidates only.
    """
    flags: list[DotConfusionFlag] = []
    for line_idx, line in enumerate(lines):
        for tok_idx, word in enumerate(line.split()):
            if len(word) < 2 or len(word) > 8:
                continue
            alts: list[str] = []
            seen: set[str] = {word}
            for pos, ch in enumerate(word):
                group = _CHAR_TO_GROUP.get(ch)
                if not group:
                    continue
                for repl in group:
                    if repl == ch:
                        continue
                    candidate = word[:pos] + repl + word[pos + 1 :]
                    if candidate in seen:
                        continue
                    seen.add(candidate)
                    if _is_known_word(candidate, store):
                        alts.append(candidate)
                        if len(alts) >= max_alternatives:
                            break
                if len(alts) >= max_alternatives:
                    break
            if alts:
                flags.append(
                    DotConfusionFlag(
                        line_index=line_idx,
                        token_index=tok_idx,
                        surface=word,
                        alternatives=alts,
                        evidence="single_dot_rasm_neighbor_in_lexicon",
                    )
                )
    return flags


def check_radif_consistency(
    poetic_lines: list[str],
    *,
    max_tail_words: int = 3,
) -> RadifConsistencyReport:
    """Detect repeated line endings (candidate Radif) without assuming every poem has one."""
    cleaned = [ln.strip() for ln in poetic_lines if ln.strip()]
    total = len(cleaned)
    if total < 4:
        return RadifConsistencyReport(
            detected_radif=None,
            matching_line_indices=[],
            total_poetic_lines=total,
            coverage_ratio=0.0,
            inconsistent_endings=[],
        )

    best_tail: str | None = None
    best_indices: list[int] = []
    # Check longest repeating suffix first (3 -> 2 -> 1 words).
    for k in range(max_tail_words, 0, -1):
        tails = [" ".join(ln.split()[-k:]) if len(ln.split()) >= k else "" for ln in cleaned]
        counts = Counter(t for t in tails if t)
        if not counts:
            continue
        top_tail, top_count = counts.most_common(1)[0]
        # Require ≥3 occurrences and ≥40% of lines to consider a candidate Radif.
        if top_count >= 3 and top_count / total >= 0.40:
            best_tail = top_tail
            best_indices = [i for i, t in enumerate(tails) if t == top_tail]
            break

    if best_tail is None:
        return RadifConsistencyReport(
            detected_radif=None,
            matching_line_indices=[],
            total_poetic_lines=total,
            coverage_ratio=0.0,
            inconsistent_endings=[],
        )

    k_len = len(best_tail.split())
    inconsistent: list[tuple[int, str]] = []
    # In ghazals, the second line of every couplet (odd index, plus matla line 0) carries Radif.
    for i, ln in enumerate(cleaned):
        if i in best_indices:
            continue
        if i % 2 == 1 or i == 0:
            words = ln.split()
            tail = " ".join(words[-k_len:]) if len(words) >= k_len else ln
            inconsistent.append((i, tail))

    return RadifConsistencyReport(
        detected_radif=best_tail,
        matching_line_indices=best_indices,
        total_poetic_lines=total,
        coverage_ratio=round(len(best_indices) / total, 4),
        inconsistent_endings=inconsistent,
    )

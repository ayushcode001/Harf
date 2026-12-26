"""M8.5 — Context-aware Persian plural-plus-Izafat (`ہائے` → `-hā-e-` / `-हा-ए-`) detector.

Never performs a global substitution, never discards or duplicates source tokens,
and explicitly guards against interjection uses of `ہائے` ("alas!").
"""

from __future__ import annotations

from dataclasses import dataclass

from app.linguistics.unicode_utils import is_persian_plural_izafat_token
from app.schemas.ir import SourceToken

# Left-context words that do NOT take Persian plural suffix `-hā-e-`.
_INVALID_LEFT = frozenset(
    {
        "میں",
        "ہم",
        "تم",
        "وہ",
        "یہ",
        "کیا",
        "کون",
        "کہ",
        "اور",
        "یا",
        "پھر",
        "تو",
        "بھی",
        "نہ",
        "نہیں",
        "مت",
        "نے",
        "کو",
        "کا",
        "کی",
        "کے",
        "سے",
        "پر",
        "تک",
        "ہو",
        "ہے",
        "ہیں",
        "تھا",
        "تھی",
        "تھے",
        "ارے",
        "واہ",
        "اف",
        "او",
        "آہ",
    }
)

# Right-context words signaling interjection ("alas!") or clause break rather than Izafat modifier.
_INVALID_RIGHT = frozenset(
    {
        "رے",
        "ری",
        "میں",
        "ہم",
        "تم",
        "وہ",
        "یہ",
        "کیا",
        "کی",
        "کا",
        "کے",
        "کو",
        "سے",
        "پر",
        "نے",
        "بھی",
        "تو",
        "ہے",
        "ہیں",
        "تھا",
        "تھی",
        "تھے",
        "ہو",
        "ہوں",
        "ہوا",
        "گیا",
        "گئی",
        "مر",
        "و",
        "اور",
        "یا",
        "اف",
        "او",
        "آہ",
        "اللہ",
        "خدا",
        "رب",
    }
)

_EXCLAMATION_PUNCT = frozenset({"!", "؟", "۔", ".", "،", "؛"})


@dataclass(frozen=True)
class PersianPluralSpan:
    """One detected `[left_token, ہائے, right_token]` Persian plural + Izafat span."""

    left_token_id: str
    ha_token_id: str
    right_token_id: str
    reason: str = "persian_plural_ha_izafat"


def detect_persian_plural_izafat_spans(
    all_tokens: list[SourceToken],
) -> list[PersianPluralSpan]:
    """Detect source-aligned `Noun/Infinitive + ہائے + Modifier` spans inside one misra.

    Guards against line-initial `ہائے`, interjection followers (`ہائے رے قسمت`,
    `ہائے میں مر گیا`), and trailing punctuation breaks (`ہائے!`).
    """
    content = [t for t in all_tokens if not t.is_punctuation]
    if len(content) < 3:
        return []

    # Map each token_id to its raw index so we can check adjacent punctuation.
    raw_idx_by_id = {t.token_id: i for i, t in enumerate(all_tokens)}
    spans: list[PersianPluralSpan] = []

    for ci in range(1, len(content) - 1):
        ha_tok = content[ci]
        if not is_persian_plural_izafat_token(ha_tok.raw_surface):
            continue
        left_tok = content[ci - 1]
        right_tok = content[ci + 1]

        if left_tok.lookup_key in _INVALID_LEFT or right_tok.lookup_key in _INVALID_RIGHT:
            continue
        if left_tok.is_written_conjunction or right_tok.is_written_conjunction:
            continue

        # Check for intervening punctuation immediately before or after `ہائے`.
        ri_left = raw_idx_by_id[left_tok.token_id]
        ri_ha = raw_idx_by_id[ha_tok.token_id]
        ri_right = raw_idx_by_id[right_tok.token_id]
        if any(
            all_tokens[k].is_punctuation and all_tokens[k].raw_surface in _EXCLAMATION_PUNCT
            for k in range(ri_left + 1, ri_right)
        ):
            continue
        # Also skip if immediately followed by `!` inside raw text slice (defensive)
        if ri_ha + 1 < len(all_tokens) and all_tokens[ri_ha + 1].raw_surface in _EXCLAMATION_PUNCT:
            continue

        spans.append(
            PersianPluralSpan(
                left_token_id=left_tok.token_id,
                ha_token_id=ha_tok.token_id,
                right_token_id=right_tok.token_id,
            )
        )
    return spans

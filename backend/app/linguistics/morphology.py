"""M6.4 — Lightweight deterministic Urdu morphological candidate analyser.

Never strips a suffix blindly: a candidate is emitted ONLY when the derived
stem matches an existing verified Tier A/B lemma in `LexicalStore`.
Inferred candidates are explicitly marked `morphology_inferred`.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.linguistics.unicode_utils import normalise_lookup_key


@dataclass(frozen=True)
class MorphCandidate:
    """One lemma-backed morphological hypothesis."""

    surface: str
    stem: str
    suffix: str
    rule_name: str
    roman_suffix: str
    deva_suffix: str
    confidence: str = "morphology_inferred"


# Ordered longest-first: (urdu_suffix, min_stem_len, rule_name, roman_suf, deva_suf, add_back)
_SUFFIX_RULES: tuple[tuple[str, int, str, str, str, tuple[str, ...]], ...] = (
    ("وں", 2, "oblique_plural_on", "oñ", "ों", ("", "ا", "ہ")),
    ("یں", 2, "plural_en", "eñ", "ें", ("", "ا", "ی")),
    ("ان", 2, "persian_plural_an", "ān", "ान", ("", "ہ")),
    ("ات", 2, "arabic_plural_at", "āt", "ात", ("", "ہ")),
    ("نا", 2, "infinitive_na", "nā", "ना", ("",)),
    ("تا", 2, "imperfective_m_sg", "tā", "ता", ("",)),
    ("تی", 2, "imperfective_f", "tī", "ती", ("",)),
    ("تے", 2, "imperfective_pl_obl", "te", "ते", ("",)),
    ("یا", 2, "perfective_m_sg", "yā", "या", ("",)),
    ("ی", 2, "adj_or_fem_i", "ī", "ी", ("", "ہ")),
    ("ے", 2, "oblique_or_pl_e", "e", "े", ("", "ا", "ہ")),
)


def analyse_morphological_candidates(
    surface: str,
    store: object,
) -> list[MorphCandidate]:
    """Generate lemma-backed morphological hypotheses without over-stemming."""
    norm = normalise_lookup_key(surface)
    if len(norm) < 3:
        return []
    has_lemma = getattr(store, "has_lemma", None)
    if has_lemma is None:
        return []

    found: list[MorphCandidate] = []
    seen_stems: set[tuple[str, str]] = set()
    for suf, min_len, rule_name, rom_s, dev_s, add_backs in _SUFFIX_RULES:
        if not norm.endswith(suf):
            continue
        base = norm[: -len(suf)]
        if len(base) < min_len:
            continue
        for back in add_backs:
            stem = base + back
            if len(stem) < min_len or stem == norm:
                continue
            if (stem, rule_name) in seen_stems:
                continue
            if has_lemma(stem):
                seen_stems.add((stem, rule_name))
                found.append(
                    MorphCandidate(
                        surface=surface,
                        stem=stem,
                        suffix=suf,
                        rule_name=rule_name,
                        roman_suffix=rom_s,
                        deva_suffix=dev_s,
                    )
                )
    return found

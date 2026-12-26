"""Lossless Unicode handling, lookup normalisation, and source-aligned tokenisation."""

from __future__ import annotations

import re
import unicodedata

from app.schemas.ir import CodePointSpan, SourceToken

# Combining short-vowel / pronunciation marks allowed to be added during vocalisation.
VOCALISATION_MARKS = frozenset(
    {
        "\u064b",  # fathatan
        "\u064c",  # dammatan
        "\u064d",  # kasratan
        "\u064e",  # zabar / fatha
        "\u064f",  # pesh / damma
        "\u0650",  # zer / kasra (incl. explicit Izafat)
        "\u0651",  # tashdid / shadda
        "\u0652",  # sukun / jazm
        "\u0654",  # combining hamza above
        "\u0656",  # subscript alef
        "\u0658",  # mark noon ghunna (combining nasalisation mark)
        "\u0670",  # superscript alef
    }
)
TAKHALLUS_MARK = "\u0614"
NOON_GHUNNA = "\u06ba"
HEH_HAMZA_ABOVE = "\u06c2"

_VOCALISATION_RE = re.compile("[" + "".join(sorted(VOCALISATION_MARKS)) + "]")
_TOKEN_RE = re.compile(r"[^\s،؛؟.,!?:;\"'()\[\]{}—–]+|[،؛؟.,!?:;\"'()\[\]{}—–]")
_PUNCT_SET = frozenset("،؛؟.,!?:;\"'()[]{}—–")

# Arabic-to-Urdu base letter folding strictly for derived lookup keys.
_ARABIC_FOLD = str.maketrans(
    {
        "\u064a": "\u06cc",  # Arabic yeh -> Urdu choti yeh
        "\u0643": "\u06a9",  # Arabic kaf -> Urdu keheh
        "\u0649": "\u06cc",  # alef maksura -> Urdu choti yeh
        "\u0647": "\u06c1",  # Arabic heh -> Urdu heh goal
        "\u0629": "\u06c1",  # teh marbuta -> Urdu heh goal
    }
)


def normalise_lookup_key(surface: str) -> str:
    """Derive a normalised lookup key without mutating the original surface form."""
    text = unicodedata.normalize("NFC", surface)
    text = text.translate(_ARABIC_FOLD)
    text = text.replace(TAKHALLUS_MARK, "")
    text = _VOCALISATION_RE.sub("", text)
    # Normalise silent-he + hamza (ۂ) to base heh goal for root lookup.
    text = text.replace(HEH_HAMZA_ABOVE, "\u06c1")
    return text.strip()


def consonantal_skeleton(text: str) -> str:
    """Extract base-letter skeleton for validating vocalisation additions."""
    norm = unicodedata.normalize("NFC", text)
    norm = norm.translate(_ARABIC_FOLD)
    norm = _VOCALISATION_RE.sub("", norm)
    norm = norm.replace(HEH_HAMZA_ABOVE, "\u06c1")
    return norm


def has_explicit_izafat_mark(surface: str) -> bool:
    """Return True if a token explicitly carries word-final Izafat orthographic evidence.

    Recognises ONLY word-final marks (never internal vowel marks like `کِتاب`):
      - Trailing kasra / zer (U+0650)
      - Precomposed silent-he + hamza (ۂ, U+06C2)
      - Decomposed silent-he + combining hamza above (ۂ U+06C1+U+0654 or هٔ U+0647+U+0654)
    """
    if not surface:
        return False
    # Strip trailing takhallus mark if attached before checking word-final mark.
    cleaned = surface.rstrip(TAKHALLUS_MARK)
    if cleaned.endswith("\u0650"):
        return True
    if cleaned.endswith(HEH_HAMZA_ABOVE):
        return True
    return cleaned.endswith(("\u06c1\u0654", "\u0647\u0654"))


# High-frequency native Urdu verbs/nouns ending in `ئے`/`ۓ` that are NOT vowel-final Izafat.
_NON_IZAFAT_YEH_FINAL = frozenset(
    {
        "آئے",
        "گئے",
        "لائے",
        "کھائے",
        "پائے",
        "چائے",
        "جائے",
        "بتائے",
        "دکھائے",
        "بنائے",
        "سنائے",
        "اٹھائے",
        "پلائے",
        "جلائے",
        "سلائے",
        "ہائے",
        "بھائے",
        "گائے",
        "رائے",
    }
)


def is_vowel_final_izafat_candidate(surface: str) -> bool:
    """Return True when a word-final `ائے`/`وئے`/`ۓ` form is a *candidate* vowel-final Izafat.

    Candidate evidence only — never an unconditional override. Excludes native Urdu
    verbs/nouns (`آئے`, `گئے`, `چائے`, `لائے`, etc.) and standalone `ہائے`.
    """
    key = normalise_lookup_key(surface)
    if not key or key in _NON_IZAFAT_YEH_FINAL:
        return False
    return key.endswith(("ائے", "وئے", "ۓ"))


def is_persian_plural_izafat_token(surface: str) -> bool:
    """Return True if normalised token is `ہائے` (Persian plural `-hā` + Izafat candidate)."""
    return normalise_lookup_key(surface) == "ہائے"


def tokenise_misra(raw_line: str, line_id: str) -> list[SourceToken]:
    """Tokenise one immutable misra line into source-aligned `SourceToken`s."""
    tokens: list[SourceToken] = []
    for idx, match in enumerate(_TOKEN_RE.finditer(raw_line), start=1):
        start, end = match.span()
        surface = match.group(0)
        is_punct = len(surface) == 1 and surface in _PUNCT_SET
        lookup = surface if is_punct else normalise_lookup_key(surface)
        is_waw = (not is_punct) and lookup == "و"
        tokens.append(
            SourceToken(
                token_id=f"{line_id}_t{idx}",
                line_id=line_id,
                span=CodePointSpan(start=start, end=end),
                raw_surface=surface,
                lookup_key=lookup,
                is_punctuation=is_punct,
                is_written_conjunction=is_waw,
            )
        )
    return tokens

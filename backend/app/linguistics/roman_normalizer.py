"""Source-aware, idempotent Roman Urdu canonicaliser for Harf v1.0 (M9.5).

Converts heterogeneous upstream dictionary Romanisations (e.g., Kaikki/Wiktionary
ISO-like `x`, `ś`, `ġ`, `c`, `õ`, `ḥ`, `ṅ`) into Harf's consistent reading
convention while preserving:
  - meaningful consonant distinctions (`ḳh`, `ġh`, `sh`, `ch`, `chh`, `q`, `f`, `z`)
  - vowel length (`ā`, `ī`, `ū`)
  - retroflexes (`ṭ`, `ḍ`, `ṛ`)
  - nasalisation (`ñ`)
  - word-internal hiatus markers (`vaj.h`, `ā.īne`, `ma'lūm`)
  - grammatical connectors (`-e-`, `-o-`, `-`)

Never performs blind global lowercase or unrestricted vowel doubling replacement.
Raw upstream strings remain preserved separately in lexical/IR provenance fields.
"""

from __future__ import annotations

import re
import unicodedata

# Upstream curly apostrophes / modifier letters -> ASCII apostrophe.
_APOSTROPHE_TRANS = str.maketrans(
    {
        "\u2019": "'",  # ’
        "\u2018": "'",  # ‘
        "\u02bb": "'",  # ʻ
        "\u02bc": "'",  # ʼ
        "\u02bf": "'",  # ʿ
    }
)

# Single-codepoint nasalised vowels (Wiktionary/ISO) -> Harf vowel + ñ.
_NASAL_VOWEL_MAP = {
    "õ": "oñ",
    "ã": "añ",
    "ũ": "uñ",
    "ẽ": "eñ",
    "ĩ": "iñ",
    "ā̃": "āñ",
    "ī̃": "īñ",
    "ū̃": "ūñ",
    "Õ": "Oñ",
    "Ã": "Añ",
    "Ũ": "Uñ",
    "Ẽ": "Eñ",
    "Ĩ": "Iñ",
}

# Patterns executed in carefully ordered, idempotent passes.
_STR_DOT_H_RE = re.compile(r"ḥ")
_DOT_H_UPPER_RE = re.compile(r"Ḥ")
_X_RE = re.compile(r"x")
_X_UPPER_RE = re.compile(r"X")
_SH_DIAC_RE = re.compile(r"[śš]")
_SH_DIAC_UPPER_RE = re.compile(r"[ŚŠ]")
_GH_BARE_RE = re.compile(r"ġ(?!h)")
_GH_BARE_UPPER_RE = re.compile(r"Ġ(?![hH])")
_C_BARE_RE = re.compile(r"c(?!h)")
_C_BARE_UPPER_RE = re.compile(r"C(?![hH])")
_VELAR_N_RE = re.compile(r"ṅ(?=[gkKG])")
_LEADING_APOS_RE = re.compile(r"(^|[\s\-('\"])'+")
_MULTI_TILDE_N_RE = re.compile(r"ñ{2,}")


def canonicalize_roman_token(
    text: str,
    *,
    source: str | None = None,
) -> str:
    """Normalise one Roman Urdu token (or hyphenated chunk) idempotently.

    `source` is accepted for provenance-aware guards (e.g., L1 curated entries
    keep intentional editorial marks like `vaj.h` / `ā.īne` untouched).
    """
    if not text:
        return text

    out = unicodedata.normalize("NFC", text)
    out = out.translate(_APOSTROPHE_TRANS)

    # Strip combining tilde nasal marks cleanly before char-by-char mapping.
    for src, dst in _NASAL_VOWEL_MAP.items():
        if src in out:
            out = out.replace(src, dst)

    # Decomposed combining tilde fallback (e.g., o + U+0303 -> oñ).
    out = re.sub(r"([āīūaeiouAEIOU])\u0303", r"\1ñ", out)

    # Combining double tilde (U+0360) from Wiktionary Urdu nasalised diphthongs:
    # e.g., bha͠ucāl -> bhauñcāl, m͠ai -> maiñ, h͠ai -> haiñ.
    out = re.sub(r"([āīūaeiouAEIOU])\u0360([āīūaeiouAEIOU])", r"\1\2ñ", out)
    out = re.sub(
        r"([bcdfghjklmnpqrstvwxyzBCDFGHJKLMNPQRSTVWXYZ])\u0360([āīūaeiouAEIOU]{1,2})",
        r"\1\2ñ",
        out,
    )
    out = out.replace("\u0360", "")

    out = _SH_DIAC_RE.sub("sh", out)
    out = _SH_DIAC_UPPER_RE.sub("Sh", out)
    out = _X_RE.sub("ḳh", out)
    out = _X_UPPER_RE.sub("Ḳh", out)
    out = _GH_BARE_RE.sub("ġh", out)
    out = _GH_BARE_UPPER_RE.sub("Ġh", out)
    out = _STR_DOT_H_RE.sub("h", out)
    out = _DOT_H_UPPER_RE.sub("H", out)
    out = _VELAR_N_RE.sub("n", out)

    # Map bare Wiktionary `c` (/tʃ/) -> `ch`, preserving `ch`/`chh`.
    # Only skip for explicit non-Urdu Latin acronyms (all-caps handled separately).
    if source is None or "l1" not in source.lower():
        out = _C_BARE_RE.sub("ch", out)
        out = _C_BARE_UPPER_RE.sub("Ch", out)
        # Drop stray leading apostrophe representing Arabic ayn (e.g., 'umr -> umr).
        # Preserve single-quoted takhallus tokens like 'ġhālib'.
        if not (len(out) >= 2 and out.startswith("'") and out.endswith("'")):
            out = _LEADING_APOS_RE.sub(r"\1", out)
        # Drop trailing apostrophe from upstream ayn (e.g., tavaqqo' -> tavaqqo, shu'ā' -> shu'ā).
        if not (len(out) >= 2 and out.startswith("'") and out.endswith("'")):
            out = re.sub(r"([āīūaeio])'$", r"\1", out)

    # Normalise accidental doubled `ḳhḥ` or `ññ` from repeated passes.
    out = out.replace("ḳhḳh", "ḳh").replace("ġhġh", "ġh")
    out = _MULTI_TILDE_N_RE.sub("ñ", out)
    return out


def canonicalize_roman_line(line: str, *, source: str | None = None) -> str:
    """Apply `canonicalize_roman_token` token-by-token preserving spaces and punctuation."""
    if not line:
        return line
    parts = re.split(r"(\s+)", line)
    return "".join(p if p.isspace() else canonicalize_roman_token(p, source=source) for p in parts)


def has_non_canonical_roman(text: str) -> list[str]:
    """Return list of non-canonical Roman marker chars present in `text`."""
    flags: list[str] = []
    for ch in ("ś", "š", "x", "ġ", "õ", "ã", "ũ", "ẽ", "ĩ", "ḥ", "ṅ", "\u0360"):
        if ch in text:
            if ch == "ġ" and not _GH_BARE_RE.search(text):
                continue
            flags.append(ch)
    if _C_BARE_RE.search(text):
        flags.append("c")
    return flags

"""E0 — Intentionally simple deterministic character-level Urdu transliterator.

Fallback policy (explicitly documented):
  - Maps base Urdu consonants with nuqta preserved (`خ` -> `ख़`/`ḳh`, `ق` -> `क़`/`q`, etc.).
  - Preserves explicit short-vowel combining marks (`U+064E`/`U+064F`/`U+0650`).
  - Does NOT infer missing short vowels, implicit Izafat, or compounds.
  - Default long/ambiguous matres lectionis (`و` -> `o`/`و`, `ی` -> `ī`) use fixed
    naive mappings to establish an honest lower-bound baseline.
"""

from __future__ import annotations

import re

# Single-character mapping: char -> (Devanagari, Roman)
CHAR_MAP: dict[str, tuple[str, str]] = {
    "ا": ("अ", "a"),
    "آ": ("आ", "ā"),
    "ب": ("ब", "b"),
    "پ": ("प", "p"),
    "ت": ("त", "t"),
    "ٹ": ("ट", "ṭ"),
    "ث": ("स", "s"),
    "ج": ("ज", "j"),
    "چ": ("च", "ch"),
    "ح": ("ह", "h"),
    "خ": ("ख़", "ḳh"),
    "د": ("द", "d"),
    "ڈ": ("ड", "ḍ"),
    "ذ": ("ज़", "z"),
    "ر": ("र", "r"),
    "ڑ": ("ड़", "ṛ"),
    "ز": ("ज़", "z"),
    "ژ": ("ज़", "zh"),
    "س": ("स", "s"),
    "ش": ("श", "sh"),
    "ص": ("स", "s"),
    "ض": ("ज़", "z"),
    "ط": ("त", "t"),
    "ظ": ("ज़", "z"),
    "ع": ("अ", "'"),
    "غ": ("ग़", "ġh"),
    "ف": ("फ़", "f"),
    "ق": ("क़", "q"),
    "ک": ("क", "k"),
    "ك": ("क", "k"),
    "گ": ("ग", "g"),
    "ل": ("ल", "l"),
    "م": ("म", "m"),
    "ن": ("न", "n"),
    "ں": ("ँ", "ñ"),
    "و": ("व", "o"),
    "ہ": ("ह", "h"),
    "ه": ("ह", "h"),
    "ھ": ("ह", "h"),
    "ۂ": ("ह-ए", "h-e"),
    "ء": ("", "."),
    "ئ": ("ई", "ī"),
    "ؤ": ("ओ", "o"),
    "ی": ("ी", "ī"),
    "ي": ("ी", "ī"),
    "ے": ("े", "e"),
    "\u064e": ("", "a"),  # zabar (inherent in Deva)
    "\u064f": ("ु", "u"),  # pesh
    "\u0650": ("ि", "i"),  # zer
    "\u0651": ("", ""),  # tashdid (ignored in naive char map)
    "\u0652": ("्", ""),  # sukun
    "\u0670": ("ा", "ā"),
    "\u0614": ("", ""),  # takhallus mark
    "،": (",", ","),
    "؛": (";", ";"),
    "؟": ("?", "?"),
}

_ASPIRATE_PAIR_DEVA = {
    "بھ": "भ",
    "پھ": "फ",
    "تھ": "थ",
    "ٹھ": "ठ",
    "جھ": "झ",
    "چھ": "छ",
    "دھ": "ध",
    "ڈھ": "ढ",
    "ڑھ": "ढ़",
    "کھ": "ख",
    "گھ": "घ",
}
_ASPIRATE_PAIR_ROMAN = {
    "بھ": "bh",
    "پھ": "ph",
    "تھ": "th",
    "ٹھ": "ṭh",
    "جھ": "jh",
    "چھ": "chh",
    "دھ": "dh",
    "ڈھ": "ḍh",
    "ڑھ": "ṛh",
    "کھ": "kh",
    "گھ": "gh",
}
_MULTI_SPACE_RE = re.compile(r"[ \t]{2,}")


def transliterate_token_e0(surface: str) -> tuple[str, str]:
    """Naive character-by-character transliteration for a single Urdu token."""
    deva_parts: list[str] = []
    roman_parts: list[str] = []
    i = 0
    n = len(surface)
    while i < n:
        pair = surface[i : i + 2]
        if pair in _ASPIRATE_PAIR_DEVA:
            deva_parts.append(_ASPIRATE_PAIR_DEVA[pair])
            roman_parts.append(_ASPIRATE_PAIR_ROMAN[pair])
            i += 2
            continue
        ch = surface[i]
        if ch in CHAR_MAP:
            d_val, r_val = CHAR_MAP[ch]
            deva_parts.append(d_val)
            roman_parts.append(r_val)
        else:
            deva_parts.append(ch)
            roman_parts.append(ch)
        i += 1
    deva = "".join(deva_parts)
    roman = "".join(roman_parts)
    return deva, roman


def transliterate_text_e0(text: str) -> tuple[str, str]:
    """Run naive E0 character mapping while preserving exact line boundaries."""
    deva_lines: list[str] = []
    roman_lines: list[str] = []
    for line in text.split("\n"):
        if not line.strip():
            deva_lines.append("")
            roman_lines.append("")
            continue
        d_toks: list[str] = []
        r_toks: list[str] = []
        for tok in line.split():
            dt, rt = transliterate_token_e0(tok)
            d_toks.append(dt)
            r_toks.append(rt)
        deva_lines.append(_MULTI_SPACE_RE.sub(" ", " ".join(d_toks)))
        roman_lines.append(_MULTI_SPACE_RE.sub(" ", " ".join(r_toks)))
    return "\n".join(deva_lines), "\n".join(roman_lines)

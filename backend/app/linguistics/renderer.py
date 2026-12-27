"""Minimal deterministic renderer for E1/E3 vocalised Urdu + BoundaryType decisions.

Renders both Devanagari and Roman Urdu from the same token-level reading to
guarantee cross-script consistency and zero Perso-Arabic leakage.
"""

from __future__ import annotations

import unicodedata

from app.linguistics.char_map import _ASPIRATE_PAIR_DEVA, _ASPIRATE_PAIR_ROMAN, CHAR_MAP
from app.linguistics.lexicon import UrduLexicon
from app.linguistics.unicode_utils import (
    HEH_HAMZA_ABOVE,
    NOON_GHUNNA,
    TAKHALLUS_MARK,
    normalise_lookup_key,
)
from app.schemas.ir import BoundaryLink, BoundaryType, SourceToken

# Provisional Harf v1.0 Devanagari vowel matras vs independent vowels.
_DEVA_MATRA = {
    "\u064e": "",  # zabar (inherent a)
    "\u064f": "ु",  # pesh
    "\u0650": "ि",  # zer
    "\u0652": "्",  # sukun
}
_DEVA_LONG_MATRA = {"ا": "ा", "و": "ो", "ی": "ी", "ے": "े"}
_ROMAN_SHORT = {"\u064e": "a", "\u064f": "u", "\u0650": "i"}

_CONSONANT_DEVA = {
    "ب": "ब",
    "پ": "प",
    "ت": "त",
    "ٹ": "ट",
    "ث": "स",
    "ج": "ज",
    "چ": "च",
    "ح": "ह",
    "خ": "ख़",
    "د": "द",
    "ڈ": "ड",
    "ذ": "ज़",
    "ر": "र",
    "ڑ": "ड़",
    "ز": "ज़",
    "ژ": "ज़",
    "س": "स",
    "ش": "श",
    "ص": "स",
    "ض": "ज़",
    "ط": "त",
    "ظ": "ज़",
    "غ": "ग़",
    "ف": "फ़",
    "ق": "क़",
    "ک": "क",
    "ك": "क",
    "گ": "ग",
    "ل": "ल",
    "م": "म",
    "ن": "न",
    "ہ": "ह",
    "ه": "ह",
    "ھ": "ह",
}
_CONSONANT_ROMAN = {
    "ب": "b",
    "پ": "p",
    "ت": "t",
    "ٹ": "ṭ",
    "ث": "s",
    "ج": "j",
    "چ": "ch",
    "ح": "h",
    "خ": "ḳh",
    "د": "d",
    "ڈ": "ḍ",
    "ذ": "z",
    "ر": "r",
    "ڑ": "ṛ",
    "ز": "z",
    "ژ": "zh",
    "س": "s",
    "ش": "sh",
    "ص": "s",
    "ض": "z",
    "ط": "t",
    "ظ": "z",
    "غ": "ġh",
    "ف": "f",
    "ق": "q",
    "ک": "k",
    "ك": "k",
    "گ": "g",
    "ل": "l",
    "م": "m",
    "ن": "n",
    "ہ": "h",
    "ه": "h",
    "ھ": "h",
}


def render_vocalised_token(
    vocalised: str,
    *,
    is_takhallus: bool = False,
) -> tuple[str, str]:
    """Deterministically render one vocalised Urdu token to (Devanagari, Roman)."""
    text = unicodedata.normalize("NFC", vocalised)
    has_takhallus = is_takhallus or (TAKHALLUS_MARK in text)
    text = text.replace(TAKHALLUS_MARK, "")
    # Strip trailing explicit Izafat kasra / heh-hamza (handled by BoundaryLink!).
    if text.endswith("\u0650"):
        text = text[:-1]
    text = text.replace(HEH_HAMZA_ABOVE, "ہ")

    # Standalone punctuation
    if text in {"،", "؛", "؟", ",", ";", "?", ".", "!"}:
        d_p, r_p = CHAR_MAP.get(text, (text, text))
        return d_p, r_p

    deva: list[str] = []
    roman: list[str] = []
    i = 0
    n = len(text)
    after_consonant = False
    _SHORT_VOWELS = {"\u064e", "\u064f", "\u0650"}
    _MATRES = {"ا", "و", "ی", "ي", "ے", "آ"}

    # Pre-scan: identify native Urdu verb/inflection pattern (e.g. رَہْتی, بولْتی, کَرْنے,
    # تُھوکْنی) where medial sukun (\u0652) should NOT emit a Devanagari halant (्).
    # Keep halant on genuine Perso-Arabic / Sanskrit clusters (e.g., فَصْل, ہِجْر, عُمْر, زُلْف).
    plain_len = sum(1 for c in text if c in _CONSONANT_DEVA or c in _MATRES)
    is_native_t_stem = (
        plain_len >= 4
        and text.endswith(("تی", "تا", "تے", "تیں", "توں", "نا", "نی", "نے", "نیں", "نوں"))
        and "\u0652" in text
    )

    while i < n:
        ch = text[i]
        pair = text[i : i + 2]
        if pair in _ASPIRATE_PAIR_DEVA:
            deva.append(_ASPIRATE_PAIR_DEVA[pair])
            roman.append(_ASPIRATE_PAIR_ROMAN[pair])
            after_consonant = True
            i += 2
            continue

        # Aspirate digraph with intervening short vowel (e.g., L2 پِھِر -> پھرِ).
        if i + 2 < n and text[i + 1] in _SHORT_VOWELS and (ch + text[i + 2]) in _ASPIRATE_PAIR_DEVA:
            digraph = ch + text[i + 2]
            vowel = text[i + 1]
            deva.append(_ASPIRATE_PAIR_DEVA[digraph])
            roman.append(_ASPIRATE_PAIR_ROMAN[digraph])
            # Attach the vowel onto the aspirated consonant.
            if vowel == "\u0650" and i + 3 < n and text[i + 3] in {"ی", "ي"}:
                deva.append("ी")
                roman.append("ī")
                after_consonant = False
                i += 4
                continue
            if vowel == "\u064f" and i + 3 < n and text[i + 3] == "و":
                deva.append("ू")
                roman.append("ū")
                after_consonant = False
                i += 4
                continue
            deva.append(_DEVA_MATRA[vowel])
            roman.append(_ROMAN_SHORT[vowel])
            after_consonant = False
            i += 3
            continue

        if ch in _CONSONANT_DEVA:
            d_c = _CONSONANT_DEVA[ch]
            r_c = _CONSONANT_ROMAN[ch]
            # Handle tashdid (gemination)
            nxt = text[i + 1] if i + 1 < n else ""
            if nxt == "\u0651":
                deva.append(d_c + "्" + d_c)
                roman.append(r_c + r_c)
                i += 2
            else:
                deva.append(d_c)
                roman.append(r_c)
                i += 1
            after_consonant = True
            continue

        if ch in _ROMAN_SHORT:
            nxt = text[i + 1] if i + 1 < n else ""
            nxt2 = text[i + 2] if i + 2 < n else ""
            # Handle short vowel + mater lectionis long vowel combos.
            # Guard: if ی/و is immediately followed by a vowel letter or short vowel
            # (e.g., بَیاں = ba-yāñ, دَوا = da-vā), treat ی/و as a consonant glide!
            if ch == "\u064e" and nxt == "ا":
                deva.append("ा" if after_consonant else "आ")
                roman.append("ā")
                after_consonant = False
                i += 2
                continue
            if (
                ch == "\u0650"
                and nxt in {"ی", "ي"}
                and nxt2 not in _MATRES
                and nxt2 not in _SHORT_VOWELS
            ):
                deva.append("ी" if after_consonant else "ई")
                roman.append("ī")
                after_consonant = False
                i += 2
                continue
            if ch == "\u064f" and nxt == "و" and nxt2 not in _MATRES and nxt2 not in _SHORT_VOWELS:
                deva.append("ू" if after_consonant else "ऊ")
                roman.append("ū")
                after_consonant = False
                i += 2
                continue
            if (
                ch == "\u064e"
                and nxt in {"ی", "ي"}
                and nxt2 not in _MATRES
                and nxt2 not in _SHORT_VOWELS
            ):
                deva.append("ै" if after_consonant else "ऐ")
                roman.append("ai")
                after_consonant = False
                i += 2
                continue
            if ch == "\u064e" and nxt == "و" and nxt2 not in _MATRES and nxt2 not in _SHORT_VOWELS:
                deva.append("ौ" if after_consonant else "औ")
                roman.append("au")
                after_consonant = False
                i += 2
                continue
            deva.append(
                _DEVA_MATRA[ch]
                if after_consonant
                else {"\u064e": "अ", "\u064f": "उ", "\u0650": "इ"}[ch]
            )
            roman.append(_ROMAN_SHORT[ch])
            after_consonant = False
            i += 1
            continue

        if ch == "\u0652":  # sukun / jazm
            # Suppress halant in native Urdu imperfect/inflection stems (-tā/-tī/-te)
            # where Devanagari orthography relies on standard Hindi/Urdu schwa deletion.
            if i + 1 < n and after_consonant and not is_native_t_stem:
                deva.append("्")
            after_consonant = False
            i += 1
            continue

        if ch == "آ":
            deva.append("आ")
            roman.append("ā")
            after_consonant = False
            i += 1
            continue

        # Consonant glide ی / و when followed by a vowel letter (e.g., بَیاں -> बयाँ / bayāñ).
        if ch in {"ی", "ي"} and i + 1 < n and text[i + 1] in {"ا", "و", "ے"}:
            deva.append("य")
            roman.append("y")
            after_consonant = True
            i += 1
            continue

        if ch == "و" and i + 1 < n and text[i + 1] in {"ا", "ی", "ي", "ے"} and not after_consonant:
            deva.append("व")
            roman.append("v")
            after_consonant = True
            i += 1
            continue

        if ch == "ا" and not after_consonant and i + 1 < n and text[i + 1] in _SHORT_VOWELS:
            # Bare alef carrying an explicit short vowel (e.g., اَسْمَاء, اُس, اِس).
            i += 1
            continue

        if ch in _DEVA_LONG_MATRA:
            if ch == "و" and i == 0 and n == 1:
                deva.append("ओ")
                roman.append("o")
            else:
                deva.append(
                    _DEVA_LONG_MATRA[ch]
                    if after_consonant
                    else {"ا": "अ", "و": "व", "ی": "ई", "ے": "ए"}[ch]
                )
                roman.append(
                    {"ا": "ā" if after_consonant else "a", "و": "o", "ی": "ī", "ے": "e"}[ch]
                )
            after_consonant = False
            i += 1
            continue

        if ch == NOON_GHUNNA:
            deva.append("ँ")
            roman.append("ñ")
            after_consonant = False
            i += 1
            continue

        if ch in {"ئ", "\u0654"}:
            if (
                i + 1 < n
                and text[i + 1] in {"ی", "ي"}
                and (i + 2 >= n or text[i + 2] not in {"ا", "و", "ے"})
            ):
                # Consume both hamza-carrier and following yeh so `ئی` emits `ई` once (never `ईई`).
                deva.append("ई")
                roman.append(".ī" if i > 0 else "ī")
                after_consonant = False
                i += 2
                continue
            deva.append("")
            roman.append("." if i > 0 else "")
            after_consonant = False
            i += 1
            continue

        if ch == "ع":
            after_consonant = False
            i += 1
            continue

        if ch in CHAR_MAP:
            d_val, r_val = CHAR_MAP[ch]
            # Avoid dangling word-final dot from standalone Arabic hamza (e.g., اَسْماء -> asmā).
            if ch == "\u0621" and i == n - 1:
                r_val = ""
            deva.append(d_val)
            roman.append(r_val)
        after_consonant = False
        i += 1

    d_out = "".join(deva)
    r_out = "".join(roman)
    if has_takhallus:
        d_out = f"'{d_out}'"
        r_out = f"'{r_out}'"
    return d_out, r_out


def render_misra(
    tokens: list[SourceToken],
    boundaries: list[BoundaryLink],
    vocalised_by_token: dict[str, str],
    *,
    lexicon: UrduLexicon | None = None,
) -> tuple[str, str]:
    """Render one ordered misra deterministically using boundary enums.

    Prefers exact verified lexicon readings when vocalised form matches a
    unique lexical reading; otherwise falls back to rule rendering.
    """
    boundary_after: dict[str, BoundaryLink] = {b.from_token_id: b for b in boundaries}
    skip_tokens: set[str] = {
        b.connector_token_id
        for b in boundaries
        if b.boundary_type == BoundaryType.ATF and b.connector_token_id is not None
    }

    d_parts: list[str] = []
    r_parts: list[str] = []

    for tok in tokens:
        if tok.token_id in skip_tokens:
            continue
        voc = vocalised_by_token.get(tok.token_id, tok.raw_surface)
        d_tok, r_tok = "", ""

        if lexicon is not None and not tok.is_punctuation:
            readings = lexicon.lookup(tok.raw_surface)
            exact_voc = [
                r
                for r in readings
                if normalise_lookup_key(r.vocalised_urdu) == normalise_lookup_key(voc)
                and (
                    r.vocalised_urdu.replace(HEH_HAMZA_ABOVE, "ہ").rstrip("\u0650")
                    == voc.replace(HEH_HAMZA_ABOVE, "ہ").rstrip("\u0650")
                )
            ]
            if len(exact_voc) == 1:
                d_tok, r_tok = exact_voc[0].devanagari, exact_voc[0].roman
            elif len(readings) == 1 and voc == tok.raw_surface:
                d_tok, r_tok = readings[0].devanagari, readings[0].roman

        if not d_tok and not r_tok:
            d_tok, r_tok = render_vocalised_token(
                voc,
                is_takhallus="\u0614" in tok.raw_surface,
            )

        d_parts.append(d_tok)
        r_parts.append(r_tok)

        link = boundary_after.get(tok.token_id)
        if link is None or link.boundary_type in {BoundaryType.SPACE, BoundaryType.UNRESOLVED}:
            d_parts.append(" ")
            r_parts.append(" ")
        elif link.boundary_type == BoundaryType.COMPOUND:
            d_parts.append("-")
            r_parts.append("-")
        elif link.boundary_type == BoundaryType.IZAFAT:
            d_parts.append("-ए-")
            r_parts.append("-e-")
        elif link.boundary_type == BoundaryType.ATF:
            d_parts.append("-ओ-")
            r_parts.append("-o-")

    return "".join(d_parts).strip(), "".join(r_parts).strip()

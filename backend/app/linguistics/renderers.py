"""Independent deterministic Devanagari and Roman Urdu renderers from shared M2 IR.

Guarantees:
  - Both scripts render strictly from the same validated IR tokens & boundaries.
  - Written standalone `و` conjunctions never produce double `-o-` connectors.
  - Unexpected Perso-Arabic or foreign-script leakage raises a warning / error flag.
"""

from __future__ import annotations

import re

from app.linguistics.renderer import render_vocalised_token
from app.linguistics.roman_normalizer import canonicalize_roman_token
from app.linguistics.unicode_utils import is_vowel_final_izafat_candidate
from app.schemas.ir import BoundaryLink, BoundaryType, MisraIR, ReadingCandidate, SherIR

_PERSO_ARABIC_RE = re.compile(
    r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF]"
)
_DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")
_BENGALI_RE = re.compile(r"[\u0980-\u09FF]")

_BOUNDARY_DEVA = {
    BoundaryType.SPACE: " ",
    BoundaryType.UNRESOLVED: " ",
    BoundaryType.COMPOUND: "-",
    BoundaryType.IZAFAT: "-ए-",
    BoundaryType.ATF: "-ओ-",
}
_BOUNDARY_ROMAN = {
    BoundaryType.SPACE: " ",
    BoundaryType.UNRESOLVED: " ",
    BoundaryType.COMPOUND: "-",
    BoundaryType.IZAFAT: "-e-",
    BoundaryType.ATF: "-o-",
}


def _select_candidate_text(
    tok_raw: str,
    cand: ReadingCandidate | None,
    *,
    script: str,
) -> tuple[str, str | None]:
    if cand is not None:
        val = cand.devanagari if script == "deva" else cand.roman
        if val and val.strip():
            # Apply confirmed takhallus single-quote convention if source carries U+0614
            out = val.strip()
            if script == "roman":
                out = canonicalize_roman_token(
                    out,
                    source="l1" if cand.candidate_id.startswith("L1_") else None,
                )
            if "\u0614" in tok_raw and not (out.startswith("'") and out.endswith("'")):
                out = f"'{out}'"
            return out, None
        d_rend, r_rend = render_vocalised_token(
            cand.phonemic_reading,
            is_takhallus="\u0614" in tok_raw,
        )
        return (d_rend if script == "deva" else canonicalize_roman_token(r_rend)), None
    d_rend, r_rend = render_vocalised_token(tok_raw, is_takhallus="\u0614" in tok_raw)
    return (
        d_rend if script == "deva" else canonicalize_roman_token(r_rend)
    ), f"unresolved_token:{tok_raw}"


def _render_misra_single_script(misra: MisraIR, *, script: str) -> tuple[str, list[str]]:
    cand_map = {c.candidate_id: c for c in misra.candidates}
    boundary_after: dict[str, BoundaryLink] = {b.from_token_id: b for b in misra.boundaries}
    skip_tokens: set[str] = {
        b.connector_token_id
        for b in misra.boundaries
        if b.boundary_type == BoundaryType.ATF and b.connector_token_id is not None
    }
    bmap = _BOUNDARY_DEVA if script == "deva" else _BOUNDARY_ROMAN

    parts: list[str] = []
    warnings: list[str] = []
    tokens = misra.tokens

    for idx, tok in enumerate(tokens):
        if tok.token_id in skip_tokens:
            continue
        if tok.is_punctuation:
            # Attach punctuation cleanly without stray preceding space
            if parts and parts[-1] == " ":
                parts.pop()
            punct_d, punct_r = render_vocalised_token(tok.raw_surface)
            parts.append(punct_d if script == "deva" else punct_r)
        else:
            cand = cand_map.get(tok.selected_candidate_id) if tok.selected_candidate_id else None
            rendered, warn = _select_candidate_text(tok.raw_surface, cand, script=script)
            if warn:
                warnings.append(warn)
            # M8/M9.5 vowel-final Izāfat dedup: prevent doubled `sadāe-e-dil` / `सदाए-ए-दिल`.
            next_link = boundary_after.get(tok.token_id) if idx + 1 < len(tokens) else None
            is_dup_tail = (script == "roman" and rendered.endswith("e") and len(rendered) > 2) or (
                script == "deva" and rendered.endswith("ए") and len(rendered) > 2
            )
            if (
                next_link is not None
                and next_link.boundary_type == BoundaryType.IZAFAT
                and is_vowel_final_izafat_candidate(tok.raw_surface)
                and is_dup_tail
            ):
                rendered = rendered[:-1]
            parts.append(rendered)

        if idx + 1 < len(tokens):
            link = boundary_after.get(tok.token_id)
            if link is not None:
                parts.append(bmap[link.boundary_type])
            else:
                parts.append(" ")

    text = "".join(parts).strip()
    if script == "deva" and (_PERSO_ARABIC_RE.search(text) or _BENGALI_RE.search(text)):
        warnings.append(f"script_leakage_in_devanagari:{misra.line_id}")
    if script == "roman" and (
        _PERSO_ARABIC_RE.search(text) or _DEVANAGARI_RE.search(text) or _BENGALI_RE.search(text)
    ):
        warnings.append(f"script_leakage_in_roman:{misra.line_id}")
    return text, warnings


def render_devanagari(sher: SherIR) -> tuple[str, list[str]]:
    """Deterministic Devanagari renderer consuming validated `SherIR`."""
    lines: list[str] = []
    warnings: list[str] = []
    for misra in sher.lines:
        txt, warns = _render_misra_single_script(misra, script="deva")
        lines.append(txt)
        warnings.extend(warns)
    return "\n".join(lines), warnings


def render_roman(sher: SherIR) -> tuple[str, list[str]]:
    """Deterministic Roman Urdu renderer consuming validated `SherIR`."""
    lines: list[str] = []
    warnings: list[str] = []
    for misra in sher.lines:
        txt, warns = _render_misra_single_script(misra, script="roman")
        lines.append(txt)
        warnings.extend(warns)
    return "\n".join(lines), warnings


def validate_cross_script_consistency(deva: str, roman: str) -> list[str]:
    """M6.14 — Structural cross-script boundary & contamination validation.

    NOTE: Structural agreement between scripts does NOT guarantee linguistic
    correctness (both scripts can agree on a wrong pronunciation).
    """
    issues: list[str] = []
    d_lines = deva.split("\n")
    r_lines = roman.split("\n")
    if len(d_lines) != len(r_lines):
        issues.append(f"line_count_mismatch:{len(d_lines)}!={len(r_lines)}")
        return issues
    for idx, (dl, rl) in enumerate(zip(d_lines, r_lines, strict=True), start=1):
        if dl.count("-ए-") != rl.count("-e-"):
            issues.append(f"L{idx}:izafat_count_mismatch:{dl.count('-ए-')}!={rl.count('-e-')}")
        if dl.count("-ओ-") != rl.count("-o-"):
            issues.append(f"L{idx}:atf_count_mismatch:{dl.count('-ओ-')}!={rl.count('-o-')}")
        if _PERSO_ARABIC_RE.search(dl) or _BENGALI_RE.search(dl):
            issues.append(f"L{idx}:script_leakage_in_devanagari")
        if _PERSO_ARABIC_RE.search(rl) or _DEVANAGARI_RE.search(rl) or _BENGALI_RE.search(rl):
            issues.append(f"L{idx}:script_leakage_in_roman")
    return issues

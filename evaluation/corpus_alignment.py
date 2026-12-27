"""Evaluation-only monotonic three-script word alignment prototype (Harf M9.6-D1).

Aligns immutable Urdu source tokens (`SourceToken`) with Devanagari and Roman Urdu
target readings using interpretable dynamic-programming transition costs backed by
lexical lookup (read-only), cross-script orthographic compatibility, and explicit
connector structure (`-e-`/`-ए-`, `-o-`/`-ओ-`, `-`).

Strictly offline and evaluation-only:
  - Never calls an LLM or modifies production transliteration behaviour.
  - Never uses naive positional `zip()`.
  - Never fabricates probability scores.
  - Abstains explicitly when alignment is ambiguous or broken.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from typing import Literal

from app.linguistics.renderer import render_vocalised_token
from app.linguistics.roman_normalizer import canonicalize_roman_token
from app.linguistics.unicode_utils import normalise_lookup_key, tokenise_misra
from app.schemas.ir import SourceToken

AlignmentStatus = Literal[
    "structurally_aligned",
    "ambiguous_alignment",
    "partial_alignment",
    "failed_alignment",
    "manual_review_required",
]

TransitionKind = Literal[
    "1:1",
    "1:2",
    "2:1",
    "atf_fold",
    "skip_src",
    "skip_tgt",
]

_TARGET_PUNCT = frozenset("،؛؟.,!?:;\"'()[]{}—–।॥")
_DEVA_IZ = "-ए-"
_DEVA_ATF = "-ओ-"
_ROM_IZ = "-e-"
_ROM_ATF = "-o-"
_PERSO_ARABIC_RE = re.compile(r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF]")
_DEVA_RE = re.compile(r"[\u0900-\u097F]")
_LATIN_RE = re.compile(r"[A-Za-z\u00C0-\u024F\u1E00-\u1EFF]")
_VOWEL_DEVA_RE = re.compile(r"[ािीुूेैोौअआइईउऊएऐओऔ्ँं़]")
_VOWEL_ROM_RE = re.compile(r"[aeiouāīūñṅṃḥ'’ʻ\.\-]")


@dataclass(frozen=True)
class TargetAtom:
    """One atomic target word or punctuation token plus its following connector code."""

    index: int
    text: str
    is_punct: bool
    connector_after: Literal["SPACE", "IZAFAT", "ATF", "COMPOUND", "END"]
    raw_span_hint: str = ""


@dataclass(frozen=True)
class AlignedPair:
    """Single monotonic alignment transition between source token span and target atom span."""

    transition: TransitionKind
    src_indices: tuple[int, ...]
    tgt_indices: tuple[int, ...]
    src_surfaces: tuple[str, ...]
    tgt_surfaces: tuple[str, ...]
    cost: float
    evidence: tuple[str, ...]


@dataclass(frozen=True)
class ScriptAlignmentResult:
    """Alignment result between Urdu source tokens and one target script."""

    script: Literal["roman", "devanagari"]
    status: AlignmentStatus
    pairs: list[AlignedPair] = field(default_factory=list)
    unaligned_src_indices: list[int] = field(default_factory=list)
    unaligned_tgt_indices: list[int] = field(default_factory=list)
    connectors_owned: dict[int, str] = field(default_factory=dict)
    ambiguous_steps: int = 0
    failure_reasons: list[str] = field(default_factory=list)
    evidence: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class ThreeScriptAlignment:
    """Combined three-script alignment outcome for one poetic line."""

    line_id: str
    status: AlignmentStatus
    urdu_tokens: list[SourceToken]
    roman: ScriptAlignmentResult
    devanagari: ScriptAlignmentResult
    cross_script_connector_match: bool
    connector_disagreements: list[str] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)


def _strip_outer_quotes_unless_takhallus(tok: str) -> str:
    # Preserve single quotes around confirmed takhallus markers when paired.
    if len(tok) >= 3 and tok.startswith("'") and tok.endswith("'"):
        return tok
    return tok.strip()


def tokenize_target_script(
    text: str,
    *,
    script: Literal["roman", "devanagari"],
) -> list[TargetAtom]:
    """Parse a Roman or Devanagari target line into ordered atoms with trailing connectors.

    Preserves Roman case, retroflexes, apostrophes, hiatus dots, Devanagari nuqtas,
    chandrabindu, combining marks, and takhallus single quotes.
    """
    norm = unicodedata.normalize("NFC", text or "").strip()
    if not norm:
        return []
    iz_tok = _ROM_IZ if script == "roman" else _DEVA_IZ
    atf_tok = _ROM_ATF if script == "roman" else _DEVA_ATF
    conn_pat = re.compile(f"({re.escape(iz_tok)}|{re.escape(atf_tok)}|-)")

    atoms: list[TargetAtom] = []
    chunks = norm.split()
    for c_idx, chunk in enumerate(chunks):
        # Split leading/trailing punctuation while keeping internal apostrophes/dots/hyphens.
        lead_punct: list[str] = []
        trail_punct: list[str] = []
        core = chunk
        while core and core[0] in _TARGET_PUNCT and core[0] != "'":
            lead_punct.append(core[0])
            core = core[1:]
        while core and core[-1] in _TARGET_PUNCT and core[-1] != "'":
            trail_punct.insert(0, core[-1])
            core = core[:-1]

        for p in lead_punct:
            atoms.append(
                TargetAtom(
                    index=len(atoms),
                    text=p,
                    is_punct=True,
                    connector_after="SPACE",
                )
            )

        if core:
            # Handle quoted takhallus without splitting off meaningful quotes.
            pieces = [x for x in conn_pat.split(core) if x]
            i = 0
            while i < len(pieces):
                part = pieces[i]
                if part in {iz_tok, atf_tok, "-"}:
                    # Standalone stray connector (e.g. malformed source).
                    atoms.append(
                        TargetAtom(
                            index=len(atoms),
                            text=part,
                            is_punct=True,
                            connector_after="SPACE",
                        )
                    )
                    i += 1
                    continue
                conn_after: Literal["SPACE", "IZAFAT", "ATF", "COMPOUND", "END"] = "SPACE"
                if i + 1 < len(pieces):
                    nxt = pieces[i + 1]
                    if nxt == iz_tok:
                        conn_after = "IZAFAT"
                        i += 2
                    elif nxt == atf_tok:
                        conn_after = "ATF"
                        i += 2
                    elif nxt == "-":
                        conn_after = "COMPOUND"
                        i += 2
                    else:
                        i += 1
                else:
                    if c_idx == len(chunks) - 1 and not trail_punct:
                        conn_after = "END"
                    i += 1
                atoms.append(
                    TargetAtom(
                        index=len(atoms),
                        text=_strip_outer_quotes_unless_takhallus(part),
                        is_punct=False,
                        connector_after=conn_after,
                    )
                )

        for p_idx, p in enumerate(trail_punct):
            conn: Literal["SPACE", "END"] = (
                "END" if c_idx == len(chunks) - 1 and p_idx == len(trail_punct) - 1 else "SPACE"
            )
            atoms.append(TargetAtom(index=len(atoms), text=p, is_punct=True, connector_after=conn))

    if atoms and atoms[-1].connector_after != "END":
        last = atoms[-1]
        atoms[-1] = TargetAtom(
            index=last.index,
            text=last.text,
            is_punct=last.is_punct,
            connector_after="END",
        )
    return atoms


def _loose_roman_skeleton(s: str) -> str:
    t = canonicalize_roman_token(s).lower().strip("'")
    for a, b in (
        ("ḳh", "kh"),
        ("ġh", "gh"),
        ("sh", "s"),
        ("chh", "c"),
        ("ch", "c"),
        ("bh", "b"),
        ("ph", "p"),
        ("th", "t"),
        ("ṭh", "t"),
        ("dh", "d"),
        ("ḍh", "d"),
        ("jh", "j"),
        ("gh", "g"),
        ("kh", "k"),
        ("aa", "a"),
        ("ee", "i"),
        ("ii", "i"),
        ("oo", "u"),
        ("uu", "u"),
        ("ā", "a"),
        ("ī", "i"),
        ("ū", "u"),
        ("ṭ", "t"),
        ("ḍ", "d"),
        ("ṛ", "r"),
        ("ñ", "n"),
    ):
        t = t.replace(a, b)
    return _VOWEL_ROM_RE.sub("", t)


def _loose_deva_skeleton(s: str) -> str:
    t = unicodedata.normalize("NFC", s).strip("'")
    return _VOWEL_DEVA_RE.sub("", t)


def _levenshtein(a: str, b: str) -> int:
    if len(a) < len(b):
        a, b = b, a
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, start=1):
        curr = [i]
        for j, cb in enumerate(b, start=1):
            curr.append(min(curr[j - 1] + 1, prev[j] + 1, prev[j - 1] + (0 if ca == cb else 1)))
        prev = curr
    return prev[-1]


def _lex_candidates_for(surface: str, lex_lookup: dict[str, set[str]] | None) -> set[str]:
    if not lex_lookup:
        return set()
    return lex_lookup.get(normalise_lookup_key(surface), set())


def _pair_cost_1to1(
    src: SourceToken,
    tgt: TargetAtom,
    *,
    script: Literal["roman", "devanagari"],
    lex_lookup: dict[str, set[str]] | None = None,
) -> tuple[float, tuple[str, ...]]:
    """Compute interpretable transition cost for aligning one Urdu token to one target atom."""
    if src.is_punctuation and tgt.is_punct:
        return (0.0, ("punct_exact",)) if src.raw_surface == tgt.text else (0.6, ("punct_map",))
    if src.is_punctuation != tgt.is_punct:
        return 6.0, ("punct_mismatch",)

    # 1. Exact read-only lexical evidence.
    tgt_cmp = (
        canonicalize_roman_token(tgt.text).lower().strip("'")
        if script == "roman"
        else unicodedata.normalize("NFC", tgt.text).strip("'")
    )
    cands = _lex_candidates_for(src.raw_surface, lex_lookup)
    if tgt_cmp and tgt_cmp in cands:
        return 0.0, ("lexicon_exact",)

    # 2. Deterministic rule rendering compatibility (never LLM).
    rule_d, rule_r = render_vocalised_token(src.raw_surface)
    if script == "roman":
        s_rule = _loose_roman_skeleton(rule_r)
        s_tgt = _loose_roman_skeleton(tgt.text)
    else:
        s_rule = _loose_deva_skeleton(rule_d)
        s_tgt = _loose_deva_skeleton(tgt.text)

    if s_rule and s_tgt and s_rule == s_tgt:
        return 0.35, ("skeleton_exact",)

    # Check lexical candidate skeletons too (e.g. `ā` vs `aa`, nuqta variation).
    for c in cands:
        sc = _loose_roman_skeleton(c) if script == "roman" else _loose_deva_skeleton(c)
        if sc and sc == s_tgt:
            return 0.25, ("lexicon_skeleton",)

    denom = max(len(s_rule), len(s_tgt), 1)
    dist = _levenshtein(s_rule, s_tgt) / denom
    if dist <= 0.35:
        return 0.7 + dist, ("skeleton_near",)
    if dist <= 0.6:
        return 1.6 + dist, ("skeleton_weak",)
    return 3.2 + dist, ("low_compat",)


def _align_single_script(
    urdu_tokens: list[SourceToken],
    tgt_atoms: list[TargetAtom],
    *,
    script: Literal["roman", "devanagari"],
    lex_lookup: dict[str, set[str]] | None = None,
) -> ScriptAlignmentResult:
    n = len(urdu_tokens)
    m = len(tgt_atoms)
    if n == 0 and m == 0:
        return ScriptAlignmentResult(script=script, status="structurally_aligned")
    if m == 0:
        return ScriptAlignmentResult(
            script=script,
            status="failed_alignment",
            unaligned_src_indices=list(range(n)),
            failure_reasons=["missing_target_script"],
        )
    if n == 0:
        return ScriptAlignmentResult(
            script=script,
            status="failed_alignment",
            unaligned_tgt_indices=list(range(m)),
            failure_reasons=["missing_source_urdu"],
        )

    INF = 1e9
    SKIP_SRC = 2.6
    SKIP_TGT = 2.6
    SPLIT_PENALTY = 0.55
    MERGE_PENALTY = 0.55
    EPS_TIE = 1e-6

    dp = [[INF] * (m + 1) for _ in range(n + 1)]
    back: list[list[tuple[int, int, TransitionKind, tuple[str, ...]] | None]] = [
        [None] * (m + 1) for _ in range(n + 1)
    ]
    ties: list[list[bool]] = [[False] * (m + 1) for _ in range(n + 1)]
    dp[0][0] = 0.0

    def _consider(
        ni: int,
        nj: int,
        cost: float,
        pi: int,
        pj: int,
        kind: TransitionKind,
        ev: tuple[str, ...],
    ) -> None:
        if cost < dp[ni][nj] - EPS_TIE:
            dp[ni][nj] = cost
            back[ni][nj] = (pi, pj, kind, ev)
            ties[ni][nj] = False
        elif (
            abs(cost - dp[ni][nj]) <= EPS_TIE
            and back[ni][nj] is not None
            and back[ni][nj][2] != kind
        ):
            # Record genuine tie between distinct transition types.
            ties[ni][nj] = True

    for i in range(n + 1):
        for j in range(m + 1):
            base = dp[i][j]
            if base >= INF:
                continue

            # 1:1
            if i < n and j < m:
                c, ev = _pair_cost_1to1(
                    urdu_tokens[i], tgt_atoms[j], script=script, lex_lookup=lex_lookup
                )
                _consider(i + 1, j + 1, base + c, i, j, "1:1", ev)

            # Written standalone `و` Atf fold: Urdu (left, و, right) <-> Target (left-o-right)
            if (
                i + 2 < n
                and j + 1 < m
                and urdu_tokens[i + 1].is_written_conjunction
                and tgt_atoms[j].connector_after == "ATF"
            ):
                cl, evl = _pair_cost_1to1(
                    urdu_tokens[i], tgt_atoms[j], script=script, lex_lookup=lex_lookup
                )
                cr, evr = _pair_cost_1to1(
                    urdu_tokens[i + 2], tgt_atoms[j + 1], script=script, lex_lookup=lex_lookup
                )
                _consider(
                    i + 3,
                    j + 2,
                    base + cl + cr + 0.05,
                    i,
                    j,
                    "atf_fold",
                    ("written_atf",) + evl + evr,
                )

            # 1:2 (one Urdu token split into 2 target atoms, e.g. compound / `ہائے`)
            if (
                i < n
                and j + 1 < m
                and not urdu_tokens[i].is_punctuation
                and not tgt_atoms[j].is_punct
                and not tgt_atoms[j + 1].is_punct
            ):
                joined = tgt_atoms[j].text + tgt_atoms[j + 1].text
                fake_atom = TargetAtom(
                    index=j, text=joined, is_punct=False, connector_after="SPACE"
                )
                c, ev = _pair_cost_1to1(
                    urdu_tokens[i], fake_atom, script=script, lex_lookup=lex_lookup
                )
                if c <= 1.2:
                    _consider(
                        i + 1, j + 2, base + c + SPLIT_PENALTY, i, j, "1:2", ("split_1_2",) + ev
                    )

            # 2:1 (two Urdu tokens merged into 1 target atom, e.g. segmentation difference)
            if (
                i + 1 < n
                and j < m
                and not tgt_atoms[j].is_punct
                and not urdu_tokens[i].is_punctuation
                and not urdu_tokens[i + 1].is_punctuation
            ):
                joined_u = urdu_tokens[i].raw_surface + urdu_tokens[i + 1].raw_surface
                fake_src = urdu_tokens[i].model_copy(
                    update={
                        "raw_surface": joined_u,
                        "lookup_key": normalise_lookup_key(joined_u),
                    }
                )
                c, ev = _pair_cost_1to1(
                    fake_src, tgt_atoms[j], script=script, lex_lookup=lex_lookup
                )
                if c <= 1.2:
                    _consider(
                        i + 2, j + 1, base + c + MERGE_PENALTY, i, j, "2:1", ("merge_2_1",) + ev
                    )

            # Skip source / target
            if i < n:
                _consider(i + 1, j, base + SKIP_SRC, i, j, "skip_src", ("unaligned_src",))
            if j < m:
                _consider(i, j + 1, base + SKIP_TGT, i, j, "skip_tgt", ("unaligned_tgt",))

    # Backtrack
    pairs: list[AlignedPair] = []
    unaligned_src: list[int] = []
    unaligned_tgt: list[int] = []
    ambiguous_steps = 0
    ci, cj = n, m
    while ci > 0 or cj > 0:
        step = back[ci][cj]
        if step is None:
            break
        pi, pj, kind, ev = step
        if ties[ci][cj]:
            ambiguous_steps += 1
        step_cost = round(dp[ci][cj] - dp[pi][pj], 4)
        s_idx = tuple(range(pi, ci))
        t_idx = tuple(range(pj, cj))
        if kind == "skip_src":
            unaligned_src.extend(s_idx)
        elif kind == "skip_tgt":
            unaligned_tgt.extend(t_idx)
        pairs.append(
            AlignedPair(
                transition=kind,
                src_indices=s_idx,
                tgt_indices=t_idx,
                src_surfaces=tuple(urdu_tokens[k].raw_surface for k in s_idx),
                tgt_surfaces=tuple(tgt_atoms[k].text for k in t_idx),
                cost=step_cost,
                evidence=ev,
            )
        )
        ci, cj = pi, pj
    pairs.reverse()
    unaligned_src.sort()
    unaligned_tgt.sort()

    # Derive connector ownership on Urdu source-token indices.
    connectors_owned: dict[int, str] = {}
    for p in pairs:
        if p.transition == "atf_fold" and len(p.src_indices) == 3:
            connectors_owned[p.src_indices[0]] = "ATF"
        elif p.transition in {"1:1", "2:1"} and p.src_indices and p.tgt_indices:
            conn = tgt_atoms[p.tgt_indices[-1]].connector_after
            if conn in {"IZAFAT", "ATF", "COMPOUND"}:
                connectors_owned[p.src_indices[-1]] = conn
        elif p.transition == "1:2" and p.src_indices and len(p.tgt_indices) == 2:
            # Record internal connector inside split token separately (e.g. `ہائے` -> `hā-e-`)
            internal = tgt_atoms[p.tgt_indices[0]].connector_after
            outer = tgt_atoms[p.tgt_indices[1]].connector_after
            if outer in {"IZAFAT", "ATF", "COMPOUND"}:
                connectors_owned[p.src_indices[0]] = outer
            elif internal in {"IZAFAT", "ATF", "COMPOUND"}:
                connectors_owned[p.src_indices[0]] = f"INTERNAL_{internal}"

    reasons: list[str] = []
    if unaligned_src:
        reasons.append(f"unaligned_src:{len(unaligned_src)}")
    if unaligned_tgt:
        reasons.append(f"unaligned_tgt:{len(unaligned_tgt)}")
    if ambiguous_steps > 0:
        reasons.append(f"ambiguous_dp_ties:{ambiguous_steps}")

    content_src_count = sum(1 for t in urdu_tokens if not t.is_punctuation)
    unaligned_content = sum(1 for idx in unaligned_src if not urdu_tokens[idx].is_punctuation)
    low_compat_count = sum(1 for p in pairs if "low_compat" in p.evidence)

    if content_src_count > 0 and unaligned_content / content_src_count > 0.35:
        status: AlignmentStatus = "failed_alignment"
        reasons.append("excessive_unaligned_source")
    elif unaligned_src or unaligned_tgt:
        status = "partial_alignment"
    elif ambiguous_steps > 0:
        status = "ambiguous_alignment"
    elif low_compat_count > 0:
        status = "manual_review_required"
        reasons.append(f"low_compat_pairs:{low_compat_count}")
    else:
        status = "structurally_aligned"

    return ScriptAlignmentResult(
        script=script,
        status=status,
        pairs=pairs,
        unaligned_src_indices=unaligned_src,
        unaligned_tgt_indices=unaligned_tgt,
        connectors_owned=connectors_owned,
        ambiguous_steps=ambiguous_steps,
        failure_reasons=reasons,
    )


def align_three_scripts(
    *,
    line_id: str,
    urdu: str,
    roman: str,
    devanagari: str,
    roman_lex_lookup: dict[str, set[str]] | None = None,
    deva_lex_lookup: dict[str, set[str]] | None = None,
) -> ThreeScriptAlignment:
    """Monotonically align one Urdu line with its Roman and Devanagari readings."""
    urdu_tokens = tokenise_misra(urdu or "", line_id=line_id)
    rom_atoms = tokenize_target_script(roman or "", script="roman")
    deva_atoms = tokenize_target_script(devanagari or "", script="devanagari")

    rom_res = _align_single_script(
        urdu_tokens, rom_atoms, script="roman", lex_lookup=roman_lex_lookup
    )
    deva_res = _align_single_script(
        urdu_tokens, deva_atoms, script="devanagari", lex_lookup=deva_lex_lookup
    )

    all_conn_keys = sorted(set(rom_res.connectors_owned) | set(deva_res.connectors_owned))
    disagreements: list[str] = []
    for k in all_conn_keys:
        rc = rom_res.connectors_owned.get(k, "NONE")
        dc = deva_res.connectors_owned.get(k, "NONE")
        if rc != dc:
            disagreements.append(f"tok{k}:roman={rc},deva={dc}")

    reasons = list(rom_res.failure_reasons) + list(deva_res.failure_reasons)
    if disagreements:
        reasons.append(f"cross_script_connector_disagreement:{len(disagreements)}")

    statuses = {rom_res.status, deva_res.status}
    if "failed_alignment" in statuses:
        overall: AlignmentStatus = "failed_alignment"
    elif disagreements or "manual_review_required" in statuses:
        overall = "manual_review_required"
    elif "partial_alignment" in statuses:
        overall = "partial_alignment"
    elif "ambiguous_alignment" in statuses:
        overall = "ambiguous_alignment"
    else:
        overall = "structurally_aligned"

    return ThreeScriptAlignment(
        line_id=line_id,
        status=overall,
        urdu_tokens=urdu_tokens,
        roman=rom_res,
        devanagari=deva_res,
        cross_script_connector_match=not disagreements,
        connector_disagreements=disagreements,
        reasons=reasons,
    )

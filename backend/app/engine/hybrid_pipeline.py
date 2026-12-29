"""M5/M6 — Integrated hybrid Urdu transliteration pipeline with fallback preservation,
provenance auditing, MWE evidence, grammar constraints, contrastive boundary selection,
and cross-script consistency validation."""

from __future__ import annotations

import time
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field

from app.engine.compact_selector import (
    _POSTPOSITIONS_AND_AUX,
    assemble_line_boundaries,
    run_compact_selector,
)
from app.engine.contrastive_selector import (
    build_contrastive_candidates,
    select_contrastive_boundary,
)
from app.engine.persian_grammar import detect_persian_plural_izafat_spans
from app.engine.phrase_selector import (
    build_joint_phrase_options,
    select_joint_phrase,
)
from app.engine.unknown_resolver import resolve_unknown_tokens
from app.linguistics.candidates import generate_token_candidates
from app.linguistics.lexical_store import LexicalStore
from app.linguistics.morphology import analyse_morphological_candidates
from app.linguistics.mwe import find_mwe_matches
from app.linguistics.prosody import check_known_bahr_compatibility
from app.linguistics.renderers import (
    render_devanagari,
    render_roman,
    validate_cross_script_consistency,
)
from app.linguistics.unicode_utils import has_explicit_izafat_mark, tokenise_misra
from app.providers.sarvam import SarvamClient, SarvamProviderError
from app.schemas.ir import (
    BoundaryLink,
    BoundaryType,
    DecisionSource,
    MisraIR,
    ReadingCandidate,
    ReviewStatus,
    SherIR,
    SourceToken,
    UncertaintyStatus,
)


class PipelineMode(StrEnum):
    """Supported execution modes for Harf's hybrid engine."""

    OFFLINE = "offline"
    HYBRID = "hybrid"
    HYBRID_PRISM = "hybrid_prism"
    DIAGNOSTIC = "diagnostic"


class PipelineResult(BaseModel):
    """Structured result emitted by the hybrid pipeline and FastAPI endpoint."""

    original: str
    devanagari: str
    roman: str
    status: str = "complete"
    warnings: list[str] = Field(default_factory=list)
    unresolved: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)
    ir: SherIR | None = None
    diagnostics: dict[str, Any] | None = None


def _prism_check_boundary(
    phrase: str,
    left: SourceToken,
    right: SourceToken,
    provider: SarvamClient,
    *,
    experiment_id: str = "m6_prism",
) -> tuple[BoundaryType | None, dict[str, Any]]:
    try:
        res = provider.decide(
            state=(
                f"Urdu phrase: {phrase}\n"
                f"Boundary between '{left.raw_surface}' and '{right.raw_surface}'."
            ),
            questions={
                "boundary": {
                    "type": "choice",
                    "instructions": (
                        f"Which grammatical boundary joins '{left.raw_surface}' and "
                        f"'{right.raw_surface}' in classical Urdu?"
                    ),
                    "criteria": {
                        "IZAFAT": "Persian Ezafe/Izafat linking modifier (-e-).",
                        "COMPOUND": "Hyphenated compound without -e-.",
                        "ATF": "Waw-e-Atf construction (-o-) via written و.",
                        "SPACE": "Ordinary word separation with no connector.",
                    },
                }
            },
            experiment_id=experiment_id,
        )
        ans = res.answers.get("boundary", {})
        choice = str(ans.get("choice", ""))
        btype = BoundaryType(choice) if choice in BoundaryType.__members__ else None
        return btype, {
            "choice": choice,
            "confidence": ans.get("confidence"),
            "probabilities": ans.get("probabilities"),
            "input_tokens": res.usage.input_tokens,
            "estimated_cost_inr": res.usage.estimated_cost_inr or 0.0,
            "latency_ms": res.usage.latency_ms,
        }
    except SarvamProviderError as exc:
        return None, {"error": exc.error_type}


def _extract_mwe_boundaries(
    content_tokens: list[SourceToken],
    store: LexicalStore,
) -> tuple[dict[tuple[str, str], tuple[BoundaryType, str]], list[dict[str, Any]]]:
    """Convert MWE phrase matches into pairwise boundary evidence (longest match wins)."""
    matches = find_mwe_matches(content_tokens, store, max_ngram=4)
    mwe_map: dict[tuple[str, str], tuple[BoundaryType, str]] = {}
    summary: list[dict[str, Any]] = []
    code_map = {
        "I": BoundaryType.IZAFAT,
        "IZAFAT": BoundaryType.IZAFAT,
        "C": BoundaryType.COMPOUND,
        "COMPOUND": BoundaryType.COMPOUND,
        "A": BoundaryType.ATF,
        "ATF": BoundaryType.ATF,
        "S": BoundaryType.SPACE,
        "SPACE": BoundaryType.SPACE,
    }
    for m in matches:
        rec = m.record
        summary.append(
            {
                "span": [m.start_idx, m.end_idx],
                "evidence_type": rec.evidence_type,
                "pattern": rec.boundary_pattern,
                "provenance": rec.provenance,
            }
        )
        pat = rec.boundary_pattern
        # Written 3-token ATF phrase: left و right -> (left, right) ATF
        if (
            rec.token_count == 3
            and pat in (["A"], ["ATF"])
            and content_tokens[m.start_idx + 1].is_written_conjunction
        ):
            pair = (content_tokens[m.start_idx].token_id, content_tokens[m.start_idx + 2].token_id)
            mwe_map.setdefault(pair, (BoundaryType.ATF, rec.provenance))
            continue
        if len(pat) == m.end_idx - m.start_idx - 1:
            for offset, code in enumerate(pat):
                bt = code_map.get(code)
                if bt is not None:
                    pair = (
                        content_tokens[m.start_idx + offset].token_id,
                        content_tokens[m.start_idx + offset + 1].token_id,
                    )
                    mwe_map.setdefault(pair, (bt, rec.provenance))
    return mwe_map, summary


def _build_safe_diagnostics(
    sher: SherIR,
    cand_meta_by_id: dict[str, dict[str, str | None]],
    morph_hint_by_tok: dict[str, list[str]],
    selection_provenance: dict[str, int],
    cross_script_issues: list[str],
    mwe_summary: list[dict[str, Any]],
    prosody_check: dict[str, Any] | None,
) -> dict[str, Any]:
    """Build UI-safe structured diagnostics (never exposes prompts, keys, or raw traces)."""
    from app.linguistics.renderers import (
        _BOUNDARY_DEVA,
        _BOUNDARY_ROMAN,
        _select_candidate_text,
    )

    tokens_out: list[dict[str, Any]] = []
    boundaries_out: list[dict[str, Any]] = []
    lines_out: list[dict[str, Any]] = []
    for line in sher.lines:
        cand_map = {c.candidate_id: c for c in line.candidates}
        tok_map = {t.token_id: t for t in line.tokens}
        boundary_after = {b.from_token_id: b for b in line.boundaries}
        skip_tokens = {
            b.connector_token_id
            for b in line.boundaries
            if b.boundary_type == BoundaryType.ATF and b.connector_token_id is not None
        }
        segments: list[dict[str, Any]] = []
        line_deva_parts: list[str] = []
        line_roman_parts: list[str] = []

        for idx, tok in enumerate(line.tokens):
            if tok.token_id in skip_tokens:
                continue
            if tok.is_punctuation:
                if (
                    segments
                    and segments[-1]["kind"] == "boundary"
                    and segments[-1]["boundary_type"] == BoundaryType.SPACE.value
                ):
                    segments.pop()
                    line_deva_parts.pop()
                    line_roman_parts.pop()
                pd, _ = _select_candidate_text(tok.raw_surface, None, script="deva")
                pr, _ = _select_candidate_text(tok.raw_surface, None, script="roman")
                segments.append(
                    {
                        "kind": "punctuation",
                        "token_id": tok.token_id,
                        "text_deva": pd,
                        "text_roman": pr,
                    }
                )
                line_deva_parts.append(pd)
                line_roman_parts.append(pr)
            else:
                sel = cand_map.get(tok.selected_candidate_id) if tok.selected_candidate_id else None
                cmeta = cand_meta_by_id.get(tok.selected_candidate_id or "", {})
                td, _ = _select_candidate_text(tok.raw_surface, sel, script="deva")
                tr, _ = _select_candidate_text(tok.raw_surface, sel, script="roman")
                tokens_out.append(
                    {
                        "token_id": tok.token_id,
                        "line_id": tok.line_id,
                        "raw_surface": tok.raw_surface,
                        "selected_roman": sel.roman if sel else None,
                        "selected_devanagari": sel.devanagari if sel else None,
                        "level": cmeta.get("level"),
                        "tier": cmeta.get("tier"),
                        "pos": cmeta.get("pos"),
                        "etymology": cmeta.get("etymology"),
                        "decision_source": tok.decision_source.value,
                        "uncertainty": tok.uncertainty.value,
                        "review_required": tok.review_status == ReviewStatus.PENDING_HUMAN_REVIEW,
                        "candidate_count": len(tok.candidate_ids),
                        "morph_hints": morph_hint_by_tok.get(tok.token_id, []),
                    }
                )
                segments.append(
                    {
                        "kind": "token",
                        "token_id": tok.token_id,
                        "raw_surface": tok.raw_surface,
                        "text_deva": td,
                        "text_roman": tr,
                        "span_start": tok.span.start,
                        "span_end": tok.span.end,
                        "level": cmeta.get("level"),
                        "tier": cmeta.get("tier"),
                        "pos": cmeta.get("pos"),
                        "etymology": cmeta.get("etymology"),
                        "decision_source": tok.decision_source.value,
                        "uncertainty": tok.uncertainty.value,
                        "review_required": tok.review_status == ReviewStatus.PENDING_HUMAN_REVIEW,
                        "candidate_count": len(tok.candidate_ids),
                        "morph_hints": morph_hint_by_tok.get(tok.token_id, []),
                    }
                )
                line_deva_parts.append(td)
                line_roman_parts.append(tr)

            if idx + 1 < len(line.tokens):
                lnk = boundary_after.get(tok.token_id)
                if lnk is not None:
                    bd = _BOUNDARY_DEVA[lnk.boundary_type]
                    br = _BOUNDARY_ROMAN[lnk.boundary_type]
                    from_tok = tok_map.get(lnk.from_token_id)
                    to_tok = tok_map.get(lnk.to_token_id)
                    segments.append(
                        {
                            "kind": "boundary",
                            "boundary_id": lnk.boundary_id,
                            "boundary_type": lnk.boundary_type.value,
                            "text_deva": bd,
                            "text_roman": br,
                            "from_surface": from_tok.raw_surface if from_tok else "",
                            "to_surface": to_tok.raw_surface if to_tok else "",
                            "evidence": [e.value for e in lnk.evidence],
                            "decision_source": lnk.decision_source.value,
                        }
                    )
                    line_deva_parts.append(bd)
                    line_roman_parts.append(br)
                else:
                    segments.append(
                        {
                            "kind": "boundary",
                            "boundary_id": f"{line.line_id}_sp_{idx}",
                            "boundary_type": BoundaryType.SPACE.value,
                            "text_deva": " ",
                            "text_roman": " ",
                            "from_surface": "",
                            "to_surface": "",
                            "evidence": [],
                            "decision_source": DecisionSource.NONE.value,
                        }
                    )
                    line_deva_parts.append(" ")
                    line_roman_parts.append(" ")

        for lnk in line.boundaries:
            boundaries_out.append(
                {
                    "boundary_id": lnk.boundary_id,
                    "line_id": lnk.line_id,
                    "from_token_id": lnk.from_token_id,
                    "to_token_id": lnk.to_token_id,
                    "boundary_type": lnk.boundary_type.value,
                    "evidence": [e.value for e in lnk.evidence],
                    "decision_source": lnk.decision_source.value,
                }
            )
        lines_out.append(
            {
                "line_id": line.line_id,
                "original": line.raw_text,
                "devanagari": "".join(line_deva_parts).strip(),
                "roman": "".join(line_roman_parts).strip(),
                "segments": segments,
            }
        )
    return {
        "selection_provenance": selection_provenance,
        "cross_script_issues": cross_script_issues,
        "mwe_matches": mwe_summary,
        "prosody_check": prosody_check,
        "tokens": tokens_out,
        "boundaries": boundaries_out,
        "lines": lines_out,
    }


def _apply_lexical_fallback(
    tokens: list[SourceToken],
    fallback_ids: set[str],
) -> None:
    """M6.1 invariant: preserve best trusted lexical reading (L1 -> Tier A -> Tier B)
    rather than degrading known words to character-level E0."""
    for tok in tokens:
        if tok.selected_candidate_id is None and tok.candidate_ids:
            tok.selected_candidate_id = tok.candidate_ids[0]
            tok.decision_source = DecisionSource.LEXICON
            if len(tok.candidate_ids) == 1:
                tok.uncertainty = UncertaintyStatus.CERTAIN
            else:
                tok.uncertainty = UncertaintyStatus.AMBIGUOUS
                tok.review_status = ReviewStatus.PENDING_HUMAN_REVIEW
            fallback_ids.add(tok.token_id)


def _format_meta_tag(meta_list: list[dict[str, str | None]]) -> str | None:
    parts: list[str] = []
    seen: set[str] = set()
    for m in meta_list:
        pos = m.get("pos") or ""
        etym = m.get("etymology") or ""
        tier = m.get("tier") or ""
        tag = "/".join(x for x in (pos, etym, f"T{tier}" if tier else "") if x)
        if tag and tag not in seen:
            seen.add(tag)
            parts.append(tag)
    return ";".join(parts[:2]) if parts else None


def run_hybrid_pipeline(
    source_text: str,
    *,
    mode: PipelineMode = PipelineMode.OFFLINE,
    store: LexicalStore,
    provider: SarvamClient | None = None,
    model_id: str = "deepseekv4.1-flash-1017",
    reasoning_effort: str | None = "none",
    enable_l3_fallback: bool = True,
    max_candidates: int = 5,
    max_prism_calls: int = 4,
    enable_fallback_fix: bool = True,
    include_lexical_meta: bool = False,
    include_grammar_constraints: bool = False,
    enable_mwe_evidence: bool = False,
    enable_morph_hints: bool = False,
    enable_morph: bool = False,
    dedupe_canonical_roman: bool = False,
    enable_contrastive_boundary: bool = False,
    enable_persian_plural: bool = False,
    enable_joint_phrase: bool = False,
    contrastive_model_id: str | None = None,
    contrastive_rotate: int = 0,
    max_contrastive_calls: int = 6,
    include_diagnostics: bool = False,
    allowed_tiers: tuple[str, ...] = ("A", "B"),
    verified_bahr: str | None = None,
    candidate_weights: str | None = None,
    use_cache: bool = True,
    experiment_id: str = "m6_pipeline",
) -> PipelineResult:
    """Execute the end-to-end Harf hybrid pipeline without cyclic fallbacks."""
    started = time.perf_counter()
    warnings: list[str] = []
    total_in = total_out = total_rsn = 0
    total_cost = 0.0
    api_calls = 0
    pruned_total = 0

    raw_lines = source_text.split("\n")
    line_records: list[tuple[str, str, list[SourceToken], list[ReadingCandidate]]] = []
    all_content_tokens: list[SourceToken] = []
    all_pairs: list[tuple[SourceToken, SourceToken]] = []
    cand_labels: dict[str, list[str]] = {}
    cand_meta_by_id: dict[str, dict[str, str | None]] = {}
    token_meta_by_tok: dict[str, str] = {}
    token_first_meta: dict[str, dict[str, str | None]] = {}
    morph_hint_by_tok: dict[str, list[str]] = {}
    unknown_tokens: list[SourceToken] = []
    known_compounds: set[tuple[str, str]] = set()
    mwe_boundaries: dict[tuple[str, str], tuple[BoundaryType, str]] = {}
    mwe_summary: list[dict[str, Any]] = []

    for line_idx, raw_line in enumerate(raw_lines, start=1):
        line_id = f"L{line_idx}"
        tokens = tokenise_misra(raw_line, line_id)
        line_cands: list[ReadingCandidate] = []
        for tok in tokens:
            tset = generate_token_candidates(
                tok,
                store,
                max_candidates=max_candidates,
                allowed_tiers=allowed_tiers,
                enable_morph=enable_morph,
                dedupe_canonical_roman=dedupe_canonical_roman,
            )
            pruned_total += tset.pruned_count
            line_cands.extend(tset.candidates)
            for cand, cmeta in zip(tset.candidates, tset.candidate_meta, strict=False):
                cand_meta_by_id[cand.candidate_id] = cmeta
            if not tok.is_punctuation:
                all_content_tokens.append(tok)
                if tset.is_unknown:
                    unknown_tokens.append(tok)
                    if enable_morph_hints:
                        hints = analyse_morphological_candidates(tok.raw_surface, store)
                        if hints:
                            morph_hint_by_tok[tok.token_id] = [
                                f"{h.stem}+{h.suffix}({h.rule_name})" for h in hints[:3]
                            ]
                cand_labels[tok.token_id] = [
                    c.phonemic_reading + (f" ({c.roman})" if c.roman else "")
                    for c in tset.candidates
                ]
                if tset.candidate_meta:
                    token_first_meta[tok.token_id] = tset.candidate_meta[0]
                    mtag = _format_meta_tag(tset.candidate_meta)
                    if mtag:
                        token_meta_by_tok[tok.token_id] = mtag
        content_only = [t for t in tokens if not t.is_punctuation]
        for i in range(len(content_only) - 1):
            a, b = content_only[i], content_only[i + 1]
            all_pairs.append((a, b))
            if store.is_known_compound(a.raw_surface, b.raw_surface):
                known_compounds.add((a.lookup_key, b.lookup_key))
        if enable_mwe_evidence and content_only:
            line_mwe, line_summary = _extract_mwe_boundaries(content_only, store)
            mwe_boundaries.update(line_mwe)
            mwe_summary.extend(line_summary)
        line_records.append((line_id, raw_line, tokens, line_cands))

    if pruned_total > 0:
        warnings.append(f"candidates_pruned:{pruned_total}")

    model_decisions: dict[tuple[str, str], BoundaryType] = {}
    compact_meta: dict[str, Any] = {}
    fallback_tok_ids: set[str] = set()
    l3_tok_ids: set[str] = set()
    use_live = mode in {PipelineMode.HYBRID, PipelineMode.HYBRID_PRISM} and provider is not None
    if mode in {PipelineMode.HYBRID, PipelineMode.HYBRID_PRISM} and provider is None:
        warnings.append("live_provider_unavailable_degraded_to_offline")

    # Step 1: Compact contextual selector
    if use_live and all_content_tokens and provider is not None:
        api_calls += 1
        r_vals, b_vals, compact_meta = run_compact_selector(
            lines=raw_lines,
            content_tokens=all_content_tokens,
            candidate_labels_by_tok=cand_labels,
            boundary_pairs=all_pairs,
            provider=provider,
            model_id=model_id,
            reasoning_effort=reasoning_effort,
            token_meta_by_tok=token_meta_by_tok if include_lexical_meta else None,
            include_grammar_rules=include_grammar_constraints,
            experiment_id=experiment_id,
        )
        total_in += compact_meta.get("input_tokens", 0)
        total_out += compact_meta.get("output_tokens", 0)
        total_rsn += compact_meta.get("reasoning_tokens", 0)
        total_cost += compact_meta.get("estimated_cost_inr", 0.0)
        warnings.extend(compact_meta.get("warnings", []))

        if enable_fallback_fix:
            # M6.1: Validate and apply r and b independently.
            if r_vals is not None:
                for tok, idx in zip(all_content_tokens, r_vals, strict=True):
                    if 0 <= idx < len(tok.candidate_ids):
                        tok.selected_candidate_id = tok.candidate_ids[idx]
                        tok.decision_source = DecisionSource.TOKEN_FACTORY
                        tok.uncertainty = (
                            UncertaintyStatus.CERTAIN
                            if len(tok.candidate_ids) == 1
                            else UncertaintyStatus.AMBIGUOUS
                        )
            if b_vals is not None:
                for pair, btype in zip(all_pairs, b_vals, strict=True):
                    model_decisions[(pair[0].token_id, pair[1].token_id)] = btype
            if r_vals is None and b_vals is None:
                warnings.append("compact_selector_failed_using_deterministic_defaults")
            elif b_vals is None:
                warnings.append("compact_selector_partial_b_invalid_preserved_r")
            elif r_vals is None:
                warnings.append("compact_selector_partial_r_invalid_preserved_b")
        else:
            # Frozen M5 R0 behaviour (both required or neither applied)
            if r_vals is not None and b_vals is not None:
                for tok, idx in zip(all_content_tokens, r_vals, strict=True):
                    if 0 <= idx < len(tok.candidate_ids):
                        tok.selected_candidate_id = tok.candidate_ids[idx]
                        tok.decision_source = DecisionSource.TOKEN_FACTORY
                        tok.uncertainty = (
                            UncertaintyStatus.CERTAIN
                            if len(tok.candidate_ids) == 1
                            else UncertaintyStatus.AMBIGUOUS
                        )
                for pair, btype in zip(all_pairs, b_vals, strict=True):
                    model_decisions[(pair[0].token_id, pair[1].token_id)] = btype
            else:
                warnings.append("compact_selector_failed_using_deterministic_defaults")
    else:
        for tok in all_content_tokens:
            if tok.candidate_ids:
                tok.selected_candidate_id = tok.candidate_ids[0]
                tok.decision_source = DecisionSource.LEXICON
                if len(tok.candidate_ids) > 1:
                    tok.uncertainty = UncertaintyStatus.AMBIGUOUS
                    tok.review_status = ReviewStatus.PENDING_HUMAN_REVIEW

    # Step 2: Bounded L3 unknown-word fallback (isolated cache, never auto-promoted)
    l3_meta: dict[str, Any] = {}
    if use_live and enable_l3_fallback and unknown_tokens and provider is not None:
        api_calls += 1
        l3_resolved, l3_meta = resolve_unknown_tokens(
            context_text=source_text,
            unknown_tokens=unknown_tokens,
            store=store,
            provider=provider,
            model_id=model_id,
            use_cache=use_cache,
            experiment_id=f"{experiment_id}_l3",
        )
        total_in += l3_meta.get("input_tokens", 0)
        total_out += l3_meta.get("output_tokens", 0)
        total_cost += l3_meta.get("estimated_cost_inr", 0.0)
        warnings.extend(l3_meta.get("warnings", []))

        for _line_id, _, tokens, line_cands in line_records:
            for tok in tokens:
                if tok.token_id in l3_resolved:
                    info = l3_resolved[tok.token_id]
                    cid = f"{tok.token_id}_l3"
                    line_cands.append(
                        ReadingCandidate(
                            candidate_id=cid,
                            phonemic_reading=info["v"],
                            devanagari=info["d"] or None,
                            roman=info["r"] or None,
                            source=DecisionSource.TOKEN_FACTORY,
                            notes=info["source"],
                        )
                    )
                    cand_meta_by_id[cid] = {
                        "level": "L3",
                        "tier": "L3",
                        "source": info["source"],
                        "pos": None,
                        "etymology": None,
                        "review_status": ReviewStatus.PENDING_HUMAN_REVIEW.value,
                    }
                    tok.candidate_ids.append(cid)
                    tok.selected_candidate_id = cid
                    tok.decision_source = DecisionSource.TOKEN_FACTORY
                    tok.uncertainty = UncertaintyStatus.AMBIGUOUS
                    tok.review_status = ReviewStatus.PENDING_HUMAN_REVIEW
                    l3_tok_ids.add(tok.token_id)

    # Preserve best trusted lexical reading when selector failed or returned -1
    if enable_fallback_fix:
        _apply_lexical_fallback(all_content_tokens, fallback_tok_ids)
    else:
        for tok in all_content_tokens:
            if tok.selected_candidate_id is None and len(tok.candidate_ids) == 1:
                tok.selected_candidate_id = tok.candidate_ids[0]
                tok.decision_source = DecisionSource.LEXICON
                tok.uncertainty = UncertaintyStatus.CERTAIN

    # Step 2a (M8.5): Context-aware Persian plural + Izafat (`ہائے` -> `-hā-e-` / `-हा-ए-`)
    forced_by_line: dict[str, dict[tuple[str, str], tuple[BoundaryType, DecisionSource, str]]] = {}
    if enable_persian_plural:
        for line_id, _raw_line, tokens, line_cands in line_records:
            spans = detect_persian_plural_izafat_spans(tokens)
            if not spans:
                continue
            tok_map = {t.token_id: t for t in tokens}
            line_forced = forced_by_line.setdefault(line_id, {})
            for sp in spans:
                ha_tok = tok_map[sp.ha_token_id]
                ha_cid = f"{ha_tok.token_id}_persian_ha"
                line_cands.append(
                    ReadingCandidate(
                        candidate_id=ha_cid,
                        phonemic_reading="ہا",
                        devanagari="हा",
                        roman="hā",
                        source=DecisionSource.RULE,
                        notes="persian_plural_suffix_ha",
                    )
                )
                cand_meta_by_id[ha_cid] = {
                    "level": "RULE",
                    "tier": "A",
                    "source": "persian_plural_ha_rule",
                    "pos": "suffix",
                    "etymology": "Persian",
                    "review_status": ReviewStatus.UNREVIEWED.value,
                }
                ha_tok.candidate_ids.append(ha_cid)
                ha_tok.selected_candidate_id = ha_cid
                ha_tok.decision_source = DecisionSource.RULE
                ha_tok.uncertainty = UncertaintyStatus.CERTAIN
                line_forced[(sp.left_token_id, sp.ha_token_id)] = (
                    BoundaryType.COMPOUND,
                    DecisionSource.RULE,
                    "persian_plural_ha",
                )
                line_forced[(sp.ha_token_id, sp.right_token_id)] = (
                    BoundaryType.IZAFAT,
                    DecisionSource.RULE,
                    "persian_plural_ha_izafat",
                )

    # Step 2b (M8.6/I4 or M6.7): Joint phrase-level selection (preferred) or pairwise contrastive
    contrastive_log: list[dict[str, Any]] = []
    contrastive_calls = 0
    if use_live and enable_joint_phrase and provider is not None:
        c_model = contrastive_model_id or model_id
        for line_id, raw_line, tokens, line_cands in line_records:
            cmap = {c.candidate_id: c for c in line_cands}
            content_only = [t for t in tokens if not t.is_punctuation]
            forced_line = forced_by_line.get(line_id, {})
            roman_toks = [
                (cmap[t.selected_candidate_id].roman if t.selected_candidate_id in cmap else None)
                or t.raw_surface
                for t in content_only
            ]
            # Find eligible non-explicit, non-forced, non-compound, non-postposition pair indices
            amb_idxs: list[int] = []
            for i in range(len(content_only) - 1):
                left, right = content_only[i], content_only[i + 1]
                if left.is_written_conjunction or right.is_written_conjunction:
                    continue
                if has_explicit_izafat_mark(left.raw_surface):
                    continue
                if (left.token_id, right.token_id) in forced_line:
                    continue
                if (left.lookup_key, right.lookup_key) in known_compounds:
                    continue
                if (left.token_id, right.token_id) in mwe_boundaries:
                    continue
                if include_grammar_constraints and right.lookup_key in _POSTPOSITIONS_AND_AUX:
                    continue
                amb_idxs.append(i)
            # Group contiguous ambiguous pairs into windows of up to 3 boundaries (4 tokens)
            pos = 0
            while pos < len(amb_idxs) and contrastive_calls < max_contrastive_calls:
                window = [amb_idxs[pos]]
                while (
                    pos + 1 < len(amb_idxs)
                    and amb_idxs[pos + 1] == window[-1] + 1
                    and len(window) < 3
                ):
                    pos += 1
                    window.append(amb_idxs[pos])
                pos += 1
                w_rom = [roman_toks[window[0]]] + [roman_toks[i + 1] for i in window]
                allowed = [
                    (BoundaryType.SPACE, BoundaryType.IZAFAT, BoundaryType.COMPOUND)
                    if len(window) == 1
                    else (BoundaryType.SPACE, BoundaryType.IZAFAT)
                    for _ in window
                ]
                opts = build_joint_phrase_options(w_rom, allowed, max_options=8)
                api_calls += 1
                contrastive_calls += 1
                picked, cmeta = select_joint_phrase(
                    urdu_context=raw_line,
                    options=opts,
                    provider=provider,
                    model_id=c_model,
                    use_paraphrase_instruction=False,
                    reasoning_effort=reasoning_effort,
                    experiment_id=f"{experiment_id}_joint",
                )
                total_in += int(cmeta.get("input_tokens", 0) or 0)
                total_out += int(cmeta.get("output_tokens", 0) or 0)
                total_cost += float(cmeta.get("estimated_cost_inr", 0.0) or 0.0)
                contrastive_log.append(
                    {
                        "window": [
                            f"{content_only[i].token_id}->{content_only[i + 1].token_id}"
                            for i in window
                        ],
                        "picked": [b.value for b in picked] if picked else None,
                        **cmeta,
                    }
                )
                if picked is not None and len(picked) == len(window):
                    for i, bt in zip(window, picked, strict=True):
                        model_decisions[
                            (content_only[i].token_id, content_only[i + 1].token_id)
                        ] = bt
    elif use_live and enable_contrastive_boundary and provider is not None:
        c_model = contrastive_model_id or model_id
        for _line_id, raw_line, tokens, line_cands in line_records:
            cmap = {c.candidate_id: c for c in line_cands}
            content_only = [t for t in tokens if not t.is_punctuation]
            roman_toks: list[str] = []
            for t in content_only:
                sc = cmap.get(t.selected_candidate_id) if t.selected_candidate_id else None
                roman_toks.append(sc.roman if sc and sc.roman else t.raw_surface)
            for i in range(len(content_only) - 1):
                if contrastive_calls >= max_contrastive_calls:
                    break
                left, right = content_only[i], content_only[i + 1]
                if left.is_written_conjunction or right.is_written_conjunction:
                    continue
                if has_explicit_izafat_mark(left.raw_surface):
                    continue
                if (left.lookup_key, right.lookup_key) in known_compounds:
                    continue
                if (left.token_id, right.token_id) in mwe_boundaries:
                    continue
                if include_grammar_constraints and right.lookup_key in _POSTPOSITIONS_AND_AUX:
                    continue
                cur = model_decisions.get((left.token_id, right.token_id))
                # Only query contrastive selector on plausible non-trivial pairs
                if cur in {BoundaryType.IZAFAT, BoundaryType.COMPOUND, BoundaryType.UNRESOLVED} or (
                    cur == BoundaryType.SPACE
                    and left.lookup_key not in _POSTPOSITIONS_AND_AUX
                    and right.lookup_key not in _POSTPOSITIONS_AND_AUX
                ):
                    cands = build_contrastive_candidates(
                        roman_toks,
                        i,
                        rotate=contrastive_rotate,
                    )
                    lm = {"tok": left.raw_surface, **(token_first_meta.get(left.token_id) or {})}
                    rm = {"tok": right.raw_surface, **(token_first_meta.get(right.token_id) or {})}
                    api_calls += 1
                    contrastive_calls += 1
                    picked, cmeta = select_contrastive_boundary(
                        urdu_line=raw_line,
                        left_meta=lm,
                        right_meta=rm,
                        candidates=cands,
                        provider=provider,
                        model_id=c_model,
                        reasoning_effort=reasoning_effort,
                        experiment_id=f"{experiment_id}_contrastive",
                    )
                    total_in += int(cmeta.get("input_tokens", 0) or 0)
                    total_out += int(cmeta.get("output_tokens", 0) or 0)
                    total_cost += float(cmeta.get("estimated_cost_inr", 0.0) or 0.0)
                    contrastive_log.append(
                        {
                            "pair": f"{left.token_id}->{right.token_id}",
                            "prev": str(cur),
                            "picked": picked.value,
                            **cmeta,
                        }
                    )
                    if picked != BoundaryType.UNRESOLVED:
                        model_decisions[(left.token_id, right.token_id)] = picked

    # Step 3: Conditional Sarvam Prism verification on ambiguous non-explicit boundaries
    prism_calls = 0
    prism_log: list[dict[str, Any]] = []
    if mode == PipelineMode.HYBRID_PRISM and provider is not None:
        for _line_id, raw_line, tokens, _ in line_records:
            content_only = [t for t in tokens if not t.is_punctuation]
            for i in range(len(content_only) - 1):
                if prism_calls >= max_prism_calls:
                    break
                left, right = content_only[i], content_only[i + 1]
                if has_explicit_izafat_mark(left.raw_surface):
                    continue
                if (left.lookup_key, right.lookup_key) in known_compounds:
                    continue
                cur = model_decisions.get((left.token_id, right.token_id))
                if cur in {BoundaryType.UNRESOLVED, BoundaryType.IZAFAT, BoundaryType.COMPOUND}:
                    api_calls += 1
                    prism_calls += 1
                    pb, pinfo = _prism_check_boundary(
                        raw_line, left, right, provider, experiment_id=f"{experiment_id}_prism"
                    )
                    total_in += int(pinfo.get("input_tokens", 0) or 0)
                    total_cost += float(pinfo.get("estimated_cost_inr", 0.0) or 0.0)
                    prism_log.append(
                        {"pair": f"{left.token_id}->{right.token_id}", "prev": str(cur), **pinfo}
                    )
                    if pb is not None and pb != cur and float(pinfo.get("confidence") or 0) >= 0.7:
                        model_decisions[(left.token_id, right.token_id)] = pb

    # Step 4: Assemble strictly single-line M2 SherIR
    misras: list[MisraIR] = []
    unresolved_tokens: list[str] = []
    for line_id, raw_line, tokens, line_cands in line_records:
        content_only = [t for t in tokens if not t.is_punctuation]
        if use_live:
            b_links, b_warns = assemble_line_boundaries(
                line_id,
                content_only,
                model_decisions,
                known_compounds=known_compounds,
                mwe_boundaries=mwe_boundaries if enable_mwe_evidence else None,
                forced_boundaries=forced_by_line.get(line_id) if enable_persian_plural else None,
                apply_grammar_constraints=include_grammar_constraints,
                source=DecisionSource.TOKEN_FACTORY,
            )
            warnings.extend(b_warns)
        else:
            b_links, b_warns = assemble_line_boundaries(
                line_id,
                content_only,
                {},
                known_compounds=known_compounds,
                mwe_boundaries=mwe_boundaries if enable_mwe_evidence else None,
                forced_boundaries=forced_by_line.get(line_id) if enable_persian_plural else None,
                apply_grammar_constraints=include_grammar_constraints,
                source=DecisionSource.RULE,
            )
            clean_links: list[BoundaryLink] = []
            for lnk in b_links:
                if lnk.boundary_type == BoundaryType.UNRESOLVED:
                    clean_links.append(lnk.model_copy(update={"boundary_type": BoundaryType.SPACE}))
                else:
                    clean_links.append(lnk)
            b_links = clean_links
            warnings.extend(b_warns)

        for tok in tokens:
            if not tok.is_punctuation and (
                tok.selected_candidate_id is None or tok.uncertainty == UncertaintyStatus.UNRESOLVED
            ):
                unresolved_tokens.append(tok.raw_surface)

        misras.append(
            MisraIR(
                line_id=line_id,
                raw_text=raw_line,
                tokens=tokens,
                boundaries=b_links,
                candidates=line_cands,
                verified_bahr=verified_bahr,
            )
        )

    sher_ir = SherIR(
        sher_id=f"{mode.value.upper()}_IR",
        raw_text=source_text,
        lines=misras,
        verified_bahr=verified_bahr,
    )

    # Step 5: Independent deterministic dual-script renderers + cross-script validation
    devanagari, d_warns = render_devanagari(sher_ir)
    roman, r_warns = render_roman(sher_ir)
    warnings.extend(d_warns)
    warnings.extend(r_warns)
    cross_script_issues = validate_cross_script_consistency(devanagari, roman)
    warnings.extend(cross_script_issues)

    # Optional M6.9 known-Bahr check (only when explicitly supplied)
    prosody_check: dict[str, Any] | None = None
    if verified_bahr is not None:
        if candidate_weights is not None:
            pa = check_known_bahr_compatibility(candidate_weights, verified_bahr)
            prosody_check = {
                "target_bahr": pa.target_bahr,
                "status": pa.status,
                "compatible": pa.compatible,
                "alignment_distance": pa.alignment_distance,
                "reason": pa.reason,
            }
        else:
            prosody_check = {
                "target_bahr": verified_bahr,
                "status": "unsupported",
                "compatible": False,
                "alignment_distance": -1,
                "reason": "syllable_weights_not_supplied",
            }

    # M6.2: Selection provenance counts (no private text leaked)
    selection_provenance = {
        "trusted_l1": 0,
        "open_l2_tier_a": 0,
        "open_l2_tier_b": 0,
        "model_selected": 0,
        "model_l3": len(l3_tok_ids),
        "morph_hint": len(morph_hint_by_tok),
        "fallback": len(fallback_tok_ids),
        "unresolved": len(unresolved_tokens),
        "review_required": 0,
    }
    for tok in all_content_tokens:
        cmeta = cand_meta_by_id.get(tok.selected_candidate_id or "", {})
        lvl = cmeta.get("level")
        tier = cmeta.get("tier")
        if lvl == "L1":
            selection_provenance["trusted_l1"] += 1
        elif lvl == "L2" and tier == "A":
            selection_provenance["open_l2_tier_a"] += 1
        elif lvl == "L2" and tier == "B":
            selection_provenance["open_l2_tier_b"] += 1
        if tok.decision_source == DecisionSource.TOKEN_FACTORY and tok.token_id not in l3_tok_ids:
            selection_provenance["model_selected"] += 1
        if tok.review_status == ReviewStatus.PENDING_HUMAN_REVIEW:
            selection_provenance["review_required"] += 1

    # M7.5: Explicit execution status so HTTP 200 never disguises degraded/failed AI Hybrid.
    compact_status = str(compact_meta.get("status")) if use_live else "offline"
    has_l3_issue = any(
        w.startswith(("l3_", "provider_error:"))
        for w in (l3_meta.get("warnings", []) if l3_meta else [])
    )
    has_contrastive_issue = any(c.get("status") != "ok" for c in contrastive_log)
    degraded_reasons: list[str] = []
    if use_live:
        if compact_status == "partial_response":
            degraded_reasons.append("compact_partial_response")
        if has_l3_issue:
            degraded_reasons.append("l3_fallback_issue")
        if has_contrastive_issue:
            bad_c = [
                f"{c.get('pair')}:{c.get('status')}"
                for c in contrastive_log
                if c.get("status") != "ok"
            ]
            degraded_reasons.append(f"contrastive_issue:{','.join(bad_c[:4])}")
        if selection_provenance["fallback"] > 0:
            degraded_reasons.append(f"fallback_tokens:{selection_provenance['fallback']}")
        if unresolved_tokens:
            degraded_reasons.append(f"unresolved_tokens:{len(unresolved_tokens)}")

    if not use_live:
        execution_status = "offline"
    elif compact_status in {"provider_error", "invalid_response"}:
        execution_status = "hybrid_failed"
    elif degraded_reasons:
        execution_status = "hybrid_degraded"
    else:
        execution_status = "hybrid_ok"

    status = "partial" if unresolved_tokens else "complete"
    if (
        any("script_leakage" in w for w in warnings)
        or cross_script_issues
        or execution_status in {"hybrid_degraded", "hybrid_failed"}
    ):
        status = "partial"

    latency_ms = round((time.perf_counter() - started) * 1000.0, 2)
    metadata: dict[str, Any] = {
        "method": f"m6_{mode.value}",
        "execution_status": execution_status,
        "degraded_reasons": degraded_reasons,
        "model_id": model_id if use_live else None,
        "prompt_version": compact_meta.get("prompt_version") if use_live else None,
        "latency_ms": latency_ms,
        "cache_hit": False,
        "api_calls": api_calls,
        "input_tokens": total_in,
        "output_tokens": total_out,
        "reasoning_tokens": total_rsn,
        "estimated_cost_inr": round(total_cost, 6),
        "compact_status": compact_status,
        "prism_checks": prism_log if prism_log else None,
        "contrastive_checks": contrastive_log if contrastive_log else None,
        "contrastive_enabled": bool(use_live and enable_contrastive_boundary),
        "l3_cache_hits": l3_meta.get("cache_hits", 0) if l3_meta else 0,
        "selection_provenance": selection_provenance,
        "mwe_matches_count": len(mwe_summary),
        "cross_script_issues": cross_script_issues,
        "prosody_check": prosody_check,
        "feature_flags": {
            "enable_morph_candidates": enable_morph,
            "dedupe_canonical_roman": dedupe_canonical_roman,
            "use_cache": use_cache,
        },
    }
    diag_payload = (
        _build_safe_diagnostics(
            sher_ir,
            cand_meta_by_id,
            morph_hint_by_tok,
            selection_provenance,
            cross_script_issues,
            mwe_summary,
            prosody_check,
        )
        if (mode == PipelineMode.DIAGNOSTIC or include_diagnostics)
        else None
    )
    return PipelineResult(
        original=source_text,
        devanagari=devanagari,
        roman=roman,
        status=status,
        warnings=warnings,
        unresolved=unresolved_tokens,
        metadata=metadata,
        ir=sher_ir if mode == PipelineMode.DIAGNOSTIC else None,
        diagnostics=diag_payload,
    )

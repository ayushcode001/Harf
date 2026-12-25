"""M5.8 — Integrated hybrid Urdu transliteration pipeline."""

from __future__ import annotations

import time
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field

from app.engine.compact_selector import assemble_line_boundaries, run_compact_selector
from app.engine.unknown_resolver import resolve_unknown_tokens
from app.linguistics.candidates import generate_token_candidates
from app.linguistics.lexical_store import LexicalStore
from app.linguistics.renderers import render_devanagari, render_roman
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


def _prism_check_boundary(
    phrase: str,
    left: SourceToken,
    right: SourceToken,
    provider: SarvamClient,
    *,
    experiment_id: str = "m5_prism",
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
    experiment_id: str = "m5_pipeline",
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
    unknown_tokens: list[SourceToken] = []
    known_compounds: set[tuple[str, str]] = set()

    for line_idx, raw_line in enumerate(raw_lines, start=1):
        line_id = f"L{line_idx}"
        tokens = tokenise_misra(raw_line, line_id)
        line_cands: list[ReadingCandidate] = []
        for tok in tokens:
            tset = generate_token_candidates(tok, store, max_candidates=max_candidates)
            pruned_total += tset.pruned_count
            line_cands.extend(tset.candidates)
            if not tok.is_punctuation:
                all_content_tokens.append(tok)
                if tset.is_unknown:
                    unknown_tokens.append(tok)
                cand_labels[tok.token_id] = [
                    c.phonemic_reading + (f" ({c.roman})" if c.roman else "")
                    for c in tset.candidates
                ]
        content_only = [t for t in tokens if not t.is_punctuation]
        for i in range(len(content_only) - 1):
            a, b = content_only[i], content_only[i + 1]
            all_pairs.append((a, b))
            if store.is_known_compound(a.raw_surface, b.raw_surface):
                known_compounds.add((a.lookup_key, b.lookup_key))
        line_records.append((line_id, raw_line, tokens, line_cands))

    if pruned_total > 0:
        warnings.append(f"candidates_pruned:{pruned_total}")

    model_decisions: dict[tuple[str, str], BoundaryType] = {}
    compact_meta: dict[str, Any] = {}
    use_live = mode in {PipelineMode.HYBRID, PipelineMode.HYBRID_PRISM} and provider is not None
    if mode in {PipelineMode.HYBRID, PipelineMode.HYBRID_PRISM} and provider is None:
        warnings.append("live_provider_unavailable_degraded_to_offline")

    # Step 1: Compact contextual selector (only when live enabled & tokens exist)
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
            experiment_id=experiment_id,
        )
        total_in += compact_meta.get("input_tokens", 0)
        total_out += compact_meta.get("output_tokens", 0)
        total_rsn += compact_meta.get("reasoning_tokens", 0)
        total_cost += compact_meta.get("estimated_cost_inr", 0.0)
        warnings.extend(compact_meta.get("warnings", []))

        if r_vals is not None and b_vals is not None:
            for tok, idx in zip(all_content_tokens, r_vals, strict=True):
                if idx >= 0 and idx < len(tok.candidate_ids):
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
        # Offline deterministic selection: first candidate (flagging ambiguity)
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
                    tok.candidate_ids.append(cid)
                    tok.selected_candidate_id = cid
                    tok.decision_source = DecisionSource.TOKEN_FACTORY
                    tok.uncertainty = UncertaintyStatus.AMBIGUOUS
                    tok.review_status = ReviewStatus.PENDING_HUMAN_REVIEW

    # Ensure offline single-candidate fallback if compact selector returned -1
    for tok in all_content_tokens:
        if tok.selected_candidate_id is None and len(tok.candidate_ids) == 1:
            tok.selected_candidate_id = tok.candidate_ids[0]
            tok.decision_source = DecisionSource.LEXICON
            tok.uncertainty = UncertaintyStatus.CERTAIN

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
                # Trigger Prism only on non-trivial / unresolved / Izafat-candidate pairs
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
                source=DecisionSource.TOKEN_FACTORY,
            )
            warnings.extend(b_warns)
        else:
            b_links, b_warns = assemble_line_boundaries(
                line_id,
                content_only,
                {},
                known_compounds=known_compounds,
                source=DecisionSource.RULE,
            )
            # In offline mode, default non-explicit/non-compound boundaries to SPACE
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
            )
        )

    sher_ir = SherIR(sher_id=f"{mode.value.upper()}_IR", raw_text=source_text, lines=misras)

    # Step 5: Independent deterministic dual-script renderers
    devanagari, d_warns = render_devanagari(sher_ir)
    roman, r_warns = render_roman(sher_ir)
    warnings.extend(d_warns)
    warnings.extend(r_warns)

    status = "partial" if unresolved_tokens else "complete"
    if any("script_leakage" in w for w in warnings):
        status = "partial"

    latency_ms = round((time.perf_counter() - started) * 1000.0, 2)
    metadata: dict[str, Any] = {
        "method": f"m5_{mode.value}",
        "model_id": model_id if use_live else None,
        "prompt_version": compact_meta.get("prompt_version") if use_live else None,
        "latency_ms": latency_ms,
        "cache_hit": False,
        "api_calls": api_calls,
        "input_tokens": total_in,
        "output_tokens": total_out,
        "reasoning_tokens": total_rsn,
        "estimated_cost_inr": round(total_cost, 6),
        "compact_status": compact_meta.get("status") if use_live else "offline",
        "prism_checks": prism_log if prism_log else None,
        "l3_cache_hits": l3_meta.get("cache_hits", 0) if l3_meta else 0,
    }
    return PipelineResult(
        original=source_text,
        devanagari=devanagari,
        roman=roman,
        status=status,
        warnings=warnings,
        unresolved=unresolved_tokens,
        metadata=metadata,
        ir=sher_ir if mode == PipelineMode.DIAGNOSTIC else None,
    )

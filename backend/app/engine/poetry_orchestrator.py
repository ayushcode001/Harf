"""M9.6.3 — Shared couplet-aware poetry orchestration for Text and Page APIs.

Guarantees identical processing, feature-flag propagation, fair per-chunk budgets,
blank-line/stanza preservation, and unique line/token/boundary IDs across:
  - `POST /api/transliterate` (single sher or multi-couplet ghazal)
  - `POST /api/page/transliterate` (OCR-edited single page)
  - Offline, Hybrid, Diagnostic, and Evaluation runs.
"""

from __future__ import annotations

import time
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.engine.hybrid_pipeline import PipelineMode, run_hybrid_pipeline
from app.linguistics.lexical_store import LexicalStore
from app.providers.sarvam import SarvamClient


class OrchestratedChunk(BaseModel):
    """Result for one bounded couplet/stanza chunk with preserved original line indices."""

    chunk_index: int
    start_line: int
    end_line: int
    original: str
    devanagari: str
    roman: str
    status: str
    execution_status: str
    warnings: list[str] = Field(default_factory=list)
    unresolved: list[str] = Field(default_factory=list)
    error: str | None = None
    latency_ms: float = 0.0
    estimated_cost_inr: float | None = None
    api_calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    reasoning_tokens: int = 0
    contrastive_calls: int = 0
    metadata: dict[str, Any] = Field(default_factory=dict)
    diagnostics: dict[str, Any] | None = None


class OrchestratedDocument(BaseModel):
    """Combined document output preserving blank lines, stanza breaks, and partial successes."""

    original: str
    devanagari: str
    roman: str
    overall_status: Literal["complete", "partial", "failed"]
    execution_status: str
    chunks: list[OrchestratedChunk]
    total_chunks: int
    succeeded_chunks: int
    failed_chunks: int
    total_latency_ms: float
    total_estimated_cost_inr: float | None = None
    warnings: list[str] = Field(default_factory=list)
    unresolved: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)
    diagnostics: dict[str, Any] | None = None


def split_poetry_into_chunks(
    text: str,
    *,
    max_lines: int = 2,
    max_chars: int = 600,
) -> list[tuple[int, int, str]]:
    """Split Urdu poetry into couplet-preserving chunks without dropping blank breaks.

    Returns list of `(start_line_0idx, end_line_0idx_inclusive, chunk_text)`.
    Handles odd line counts, standalone misras, headings/dedications, and blank lines.
    """
    raw_lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    stanzas: list[tuple[int, int, str]] = []
    cur_start: int | None = None
    cur_lines: list[str] = []

    for idx, line in enumerate(raw_lines):
        if line.strip():
            if cur_start is None:
                cur_start = idx
            cur_lines.append(line)
        elif cur_lines and cur_start is not None:
            stanzas.append((cur_start, idx - 1, "\n".join(cur_lines)))
            cur_start = None
            cur_lines = []
    if cur_lines and cur_start is not None:
        stanzas.append((cur_start, len(raw_lines) - 1, "\n".join(cur_lines)))

    if not stanzas:
        return []

    chunks: list[tuple[int, int, str]] = []
    buf_start: int | None = None
    buf_end = 0
    buf_parts: list[str] = []
    buf_lines = 0
    buf_chars = 0

    def _flush() -> None:
        nonlocal buf_start, buf_end, buf_parts, buf_lines, buf_chars
        if buf_parts and buf_start is not None:
            chunks.append((buf_start, buf_end, "\n\n".join(buf_parts)))
        buf_start = None
        buf_end = 0
        buf_parts = []
        buf_lines = 0
        buf_chars = 0

    for s_start, s_end, s_text in stanzas:
        s_lines_list = s_text.split("\n")
        s_line_count = len(s_lines_list)
        s_char_count = len(s_text)

        if s_line_count > max_lines or s_char_count > max_chars:
            _flush()
            step = max(2, min(max_lines, 6)) if max_lines >= 2 else 1
            sub_idx = 0
            while sub_idx < s_line_count:
                take = step
                while (
                    take > 1 and len("\n".join(s_lines_list[sub_idx : sub_idx + take])) > max_chars
                ):
                    take -= 1
                piece_lines = s_lines_list[sub_idx : sub_idx + take]
                chunks.append(
                    (
                        s_start + sub_idx,
                        s_start + sub_idx + len(piece_lines) - 1,
                        "\n".join(piece_lines),
                    )
                )
                sub_idx += take
            continue

        projected_lines = buf_lines + s_line_count + (1 if buf_parts else 0)
        projected_chars = buf_chars + s_char_count + (2 if buf_parts else 0)
        if buf_parts and (projected_lines > max_lines or projected_chars > max_chars):
            _flush()

        if buf_start is None:
            buf_start = s_start
        buf_end = s_end
        buf_parts.append(s_text)
        buf_lines = (buf_lines + 1 if buf_lines else 0) + s_line_count
        buf_chars = (buf_chars + 2 if buf_chars else 0) + s_char_count

    _flush()
    return chunks


def _rekey_diagnostics_line_ids(
    chunk_diag: dict[str, Any],
    *,
    start_line_0idx: int,
    chunk_idx: int,
) -> dict[str, Any]:
    """Rewrite chunk-local `L1`/`L2` IDs into globally unique document-level `L{n}` IDs."""
    id_map: dict[str, str] = {}
    new_lines: list[dict[str, Any]] = []
    for offset, ln in enumerate(chunk_diag.get("lines") or []):
        old_id = str(ln.get("line_id") or f"L{offset + 1}")
        new_id = f"L{start_line_0idx + offset + 1}"
        id_map[old_id] = new_id
        new_segs = []
        for seg in ln.get("segments") or []:
            s_copy = dict(seg)
            if "token_id" in s_copy:
                s_copy["token_id"] = str(s_copy["token_id"]).replace(f"{old_id}_", f"{new_id}_", 1)
            if "boundary_id" in s_copy:
                s_copy["boundary_id"] = str(s_copy["boundary_id"]).replace(
                    f"{old_id}_", f"{new_id}_", 1
                )
            new_segs.append(s_copy)
        new_lines.append({**ln, "line_id": new_id, "segments": new_segs})

    new_tokens = []
    for tok in chunk_diag.get("tokens") or []:
        t_copy = dict(tok)
        old_lid = str(t_copy.get("line_id") or "")
        new_lid = id_map.get(old_lid, f"C{chunk_idx + 1}_{old_lid}")
        t_copy["line_id"] = new_lid
        t_copy["token_id"] = str(t_copy.get("token_id") or "").replace(
            f"{old_lid}_", f"{new_lid}_", 1
        )
        new_tokens.append(t_copy)

    new_boundaries = []
    for bnd in chunk_diag.get("boundaries") or []:
        b_copy = dict(bnd)
        old_lid = str(b_copy.get("line_id") or "")
        new_lid = id_map.get(old_lid, f"C{chunk_idx + 1}_{old_lid}")
        b_copy["line_id"] = new_lid
        for fk in ("boundary_id", "from_token_id", "to_token_id"):
            if fk in b_copy:
                b_copy[fk] = str(b_copy[fk]).replace(f"{old_lid}_", f"{new_lid}_", 1)
        new_boundaries.append(b_copy)

    return {
        **chunk_diag,
        "lines": new_lines,
        "tokens": new_tokens,
        "boundaries": new_boundaries,
    }


def _reconstruct_with_blanks(
    raw_text: str,
    chunks: list[OrchestratedChunk],
    field: Literal["original", "devanagari", "roman"],
) -> str:
    """Place chunk output lines back onto exact original blank/non-blank line positions."""
    norm_lines = raw_text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    out_lines = ["" for _ in norm_lines]
    for ch in chunks:
        val = getattr(ch, field)
        if not val and field != "original":
            continue
        pieces = val.split("\n")
        target_indices = [i for i in range(ch.start_line, ch.end_line + 1) if i < len(out_lines)]
        for offset, line_idx in enumerate(target_indices):
            if offset < len(pieces):
                out_lines[line_idx] = pieces[offset]
            elif field == "original":
                out_lines[line_idx] = norm_lines[line_idx]
    return "\n".join(out_lines)


def orchestrate_poetry_document(
    text: str,
    *,
    mode: PipelineMode,
    store: LexicalStore,
    provider: SarvamClient | None = None,
    model_id: str = "deepseekv4.1-flash-1017",
    chunk_max_lines: int = 2,
    chunk_max_chars: int = 600,
    pacing_seconds: float = 0.0,
    enable_morph: bool = False,
    dedupe_canonical_roman: bool = False,
    enable_contrastive_boundary: bool = True,
    max_contrastive_per_chunk: int = 6,
    max_contrastive_document: int = 24,
    include_diagnostics: bool = False,
    verified_bahr: str | None = None,
    use_cache: bool = True,
    experiment_id: str = "orchestrated",
    pipeline_fn: Any | None = None,
) -> OrchestratedDocument:
    """Process any sher, ghazal, or edited page via one shared bounded orchestrator."""
    runner = pipeline_fn or run_hybrid_pipeline
    want_diagnostics = bool(include_diagnostics or mode == PipelineMode.DIAGNOSTIC)
    chunks_spec = split_poetry_into_chunks(
        text,
        max_lines=chunk_max_lines,
        max_chars=chunk_max_chars,
    )
    chunk_results: list[OrchestratedChunk] = []
    warnings: list[str] = []
    all_unresolved: list[str] = []
    all_degraded_reasons: list[str] = []
    t_all = time.perf_counter()

    total_cost = 0.0
    any_cost = False
    total_api = total_in = total_out = total_rsn = 0
    contrastive_used = 0
    succeeded = failed = 0
    merged_prov: dict[str, int] = {
        "trusted_l1": 0,
        "open_l2_tier_a": 0,
        "open_l2_tier_b": 0,
        "model_selected": 0,
        "model_l3": 0,
        "morph_hint": 0,
        "fallback": 0,
        "unresolved": 0,
        "review_required": 0,
    }
    merged_lines_diag: list[dict[str, Any]] = []
    merged_tokens_diag: list[dict[str, Any]] = []
    merged_bounds_diag: list[dict[str, Any]] = []
    merged_mwe: list[dict[str, Any]] = []
    merged_cross: list[str] = []
    merged_prosody: dict[str, Any] | None = None
    any_hybrid_ok = False
    any_hybrid_degraded = False
    any_hybrid_failed = False

    use_live = mode in {PipelineMode.HYBRID, PipelineMode.HYBRID_PRISM} and provider is not None

    for idx, (s_line, e_line, chunk_text) in enumerate(chunks_spec):
        if idx > 0 and use_live and pacing_seconds > 0:
            time.sleep(pacing_seconds)

        remaining_contrastive = max(0, max_contrastive_document - contrastive_used)
        chunk_cap = min(max_contrastive_per_chunk, remaining_contrastive)
        t0 = time.perf_counter()
        try:
            res = runner(
                chunk_text,
                mode=mode,
                store=store,
                provider=provider,
                model_id=model_id,
                enable_fallback_fix=True,
                include_lexical_meta=True,
                include_grammar_constraints=True,
                enable_mwe_evidence=True,
                enable_morph_hints=True,
                enable_morph=enable_morph,
                dedupe_canonical_roman=dedupe_canonical_roman,
                enable_persian_plural=True,
                enable_joint_phrase=bool(enable_contrastive_boundary and chunk_cap > 0),
                enable_contrastive_boundary=bool(enable_contrastive_boundary and chunk_cap > 0),
                contrastive_model_id=model_id,
                max_contrastive_calls=chunk_cap,
                include_diagnostics=want_diagnostics,
                verified_bahr=verified_bahr,
                use_cache=use_cache,
                experiment_id=f"{experiment_id}_c{idx + 1}",
            )
            elapsed = round((time.perf_counter() - t0) * 1000.0, 2)
            raw_cost = res.metadata.get("estimated_cost_inr")
            c_cost = float(raw_cost) if isinstance(raw_cost, (int, float)) else None
            if c_cost is not None:
                total_cost += c_cost
                any_cost = True
            c_checks = res.metadata.get("contrastive_checks") or []
            c_used = len(c_checks) if isinstance(c_checks, list) else 0
            contrastive_used += c_used
            total_api += int(res.metadata.get("api_calls") or 0)
            total_in += int(res.metadata.get("input_tokens") or 0)
            total_out += int(res.metadata.get("output_tokens") or 0)
            total_rsn += int(res.metadata.get("reasoning_tokens") or 0)
            exec_s = str(res.metadata.get("execution_status") or res.status)
            if exec_s == "hybrid_ok":
                any_hybrid_ok = True
            elif exec_s == "hybrid_degraded":
                any_hybrid_degraded = True
            elif exec_s == "hybrid_failed":
                any_hybrid_failed = True
            all_degraded_reasons.extend(res.metadata.get("degraded_reasons") or [])
            warnings.extend(res.warnings)
            all_unresolved.extend(res.unresolved)
            prov = res.metadata.get("selection_provenance") or {}
            for pk in merged_prov:
                merged_prov[pk] += int(prov.get(pk) or 0)

            rekeyed_diag: dict[str, Any] | None = None
            if want_diagnostics and res.diagnostics:
                rekeyed_diag = _rekey_diagnostics_line_ids(
                    res.diagnostics, start_line_0idx=s_line, chunk_idx=idx
                )
                merged_lines_diag.extend(rekeyed_diag.get("lines") or [])
                merged_tokens_diag.extend(rekeyed_diag.get("tokens") or [])
                merged_bounds_diag.extend(rekeyed_diag.get("boundaries") or [])
                merged_mwe.extend(rekeyed_diag.get("mwe_matches") or [])
                merged_cross.extend(rekeyed_diag.get("cross_script_issues") or [])
                if merged_prosody is None and rekeyed_diag.get("prosody_check") is not None:
                    merged_prosody = rekeyed_diag["prosody_check"]

            if enable_contrastive_boundary and use_live and remaining_contrastive == 0:
                warnings.append(f"contrastive_budget_exhausted_at_chunk:{idx + 1}")

            chunk_results.append(
                OrchestratedChunk(
                    chunk_index=idx,
                    start_line=s_line,
                    end_line=e_line,
                    original=res.original,
                    devanagari=res.devanagari,
                    roman=res.roman,
                    status=res.status,
                    execution_status=exec_s,
                    warnings=list(res.warnings),
                    unresolved=list(res.unresolved),
                    latency_ms=elapsed,
                    estimated_cost_inr=c_cost,
                    api_calls=int(res.metadata.get("api_calls") or 0),
                    input_tokens=int(res.metadata.get("input_tokens") or 0),
                    output_tokens=int(res.metadata.get("output_tokens") or 0),
                    reasoning_tokens=int(res.metadata.get("reasoning_tokens") or 0),
                    contrastive_calls=c_used,
                    metadata=dict(res.metadata),
                    diagnostics=rekeyed_diag,
                )
            )
            succeeded += 1
        except Exception:
            elapsed = round((time.perf_counter() - t0) * 1000.0, 2)
            failed += 1
            msg = f"Chunk {idx + 1} (lines {s_line + 1}–{e_line + 1}) failed to transliterate."
            warnings.append(msg)
            any_hybrid_failed = any_hybrid_failed or use_live
            chunk_results.append(
                OrchestratedChunk(
                    chunk_index=idx,
                    start_line=s_line,
                    end_line=e_line,
                    original=chunk_text,
                    devanagari="",
                    roman="",
                    status="failed",
                    execution_status="failed",
                    error=msg,
                    latency_ms=elapsed,
                )
            )

    total_latency = round((time.perf_counter() - t_all) * 1000.0, 2)
    if failed == 0:
        overall: Literal["complete", "partial", "failed"] = (
            "partial"
            if (any_hybrid_degraded or any_hybrid_failed or all_unresolved or merged_cross)
            else "complete"
        )
    elif succeeded > 0:
        overall = "partial"
    else:
        overall = "failed"

    if not use_live:
        exec_overall = "offline"
    elif any_hybrid_failed and not any_hybrid_ok and not any_hybrid_degraded:
        exec_overall = "hybrid_failed"
    elif any_hybrid_failed or any_hybrid_degraded or failed > 0:
        exec_overall = "hybrid_degraded"
    else:
        exec_overall = "hybrid_ok"

    # Preserve exact blank-line breaks in reconstructed outputs & diagnostics lines.
    orig_out = _reconstruct_with_blanks(text, chunk_results, "original")
    deva_out = _reconstruct_with_blanks(text, chunk_results, "devanagari")
    rom_out = _reconstruct_with_blanks(text, chunk_results, "roman")

    diag_out: dict[str, Any] | None = None
    if want_diagnostics:
        norm_lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
        by_lid = {str(ln["line_id"]): ln for ln in merged_lines_diag}
        ordered_lines: list[dict[str, Any]] = []
        for idx, raw_ln in enumerate(norm_lines, start=1):
            lid = f"L{idx}"
            if lid in by_lid:
                ordered_lines.append(by_lid[lid])
            elif not raw_ln.strip():
                ordered_lines.append(
                    {
                        "line_id": lid,
                        "original": "",
                        "devanagari": "",
                        "roman": "",
                        "segments": [],
                    }
                )
        diag_out = {
            "selection_provenance": merged_prov,
            "cross_script_issues": merged_cross,
            "mwe_matches": merged_mwe,
            "prosody_check": merged_prosody,
            "tokens": merged_tokens_diag,
            "boundaries": merged_bounds_diag,
            "lines": ordered_lines,
        }

    metadata: dict[str, Any] = {
        "method": f"m6_{mode.value}",
        "execution_status": exec_overall,
        "degraded_reasons": all_degraded_reasons,
        "model_id": model_id if use_live else None,
        "latency_ms": total_latency,
        "cache_hit": False,
        "api_calls": total_api,
        "input_tokens": total_in,
        "output_tokens": total_out,
        "reasoning_tokens": total_rsn,
        "estimated_cost_inr": round(total_cost, 6) if any_cost else 0.0,
        "contrastive_enabled": bool(use_live and enable_contrastive_boundary),
        "contrastive_calls_total": contrastive_used,
        "chunk_count": len(chunk_results),
        "selection_provenance": merged_prov,
        "cross_script_issues": merged_cross,
        "feature_flags": {
            "enable_morph_candidates": enable_morph,
            "dedupe_canonical_roman": dedupe_canonical_roman,
            "use_cache": use_cache,
        },
    }

    return OrchestratedDocument(
        original=orig_out,
        devanagari=deva_out,
        roman=rom_out,
        overall_status=overall,
        execution_status=exec_overall,
        chunks=chunk_results,
        total_chunks=len(chunk_results),
        succeeded_chunks=succeeded,
        failed_chunks=failed,
        total_latency_ms=total_latency,
        total_estimated_cost_inr=round(total_cost, 6) if any_cost else None,
        warnings=warnings,
        unresolved=all_unresolved,
        metadata=metadata,
        diagnostics=diag_out,
    )

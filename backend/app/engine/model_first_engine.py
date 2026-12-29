"""Isolated experimental Model-First linguistic reconstruction engine (A0–A7).

STRICT ISOLATION:
- NOT activated in active FastAPI routes or default production configuration.
- Zero dictionary/lexicon writes or corpus expansion.
- Supports mocked providers seamlessly for offline testing.
- Preserves immutable source Urdu, tracks unresolved spans honestly, and bounds repair passes.
"""

from __future__ import annotations

import json
import re
import time
from typing import Any

from app.engine.hybrid_pipeline import PipelineMode
from app.engine.model_first_prompts import (
    A1_DIRECT_SYSTEM_PROMPT,
    A2_EXPERT_SYSTEM_PROMPT,
    A3_GHAZAL_SHER_SYSTEM_PROMPT,
    A4_VOCALISED_SYSTEM_PROMPT,
    A5_ALIGNED_SYSTEM_PROMPT,
    A6_VERIFY_SYSTEM_PROMPT,
    MF_PROMPT_VERSIONS,
    build_a7_system_prompt,
    build_user_payload,
)
from app.engine.model_first_validators import (
    align_spans_in_line,
    assemble_line_from_items,
    build_repair_prompt_payload,
    render_item_from_vocalisation,
    validate_dual_strings,
    validate_span_items,
)
from app.engine.poetry_orchestrator import orchestrate_poetry_document
from app.linguistics.lexical_store import LexicalStore
from app.providers.sarvam import SarvamClient, SarvamProviderError
from app.schemas.model_first import (
    A4_VOCALISED_RESPONSE_FORMAT,
    A5_ALIGNED_RESPONSE_FORMAT,
    A6_VERIFY_RESPONSE_FORMAT,
    DUAL_SCRIPT_RESPONSE_FORMAT,
    ArchitectureId,
    ModelFirstBoundary,
    ModelFirstLineResult,
    ModelFirstResult,
    ModelFirstSpanItem,
    UncertaintyLevel,
    ValidationIssue,
)


def _strip_json_fences(raw_text: str) -> str:
    txt = raw_text.strip()
    if txt.startswith("```"):
        txt = re.sub(r"^```(?:json)?\s*|\s*```$", "", txt, flags=re.I | re.S).strip()
    return txt


def _parse_json_obj(raw_content: str) -> tuple[dict[str, Any] | None, str | None]:
    try:
        data = json.loads(_strip_json_fences(raw_content))
    except json.JSONDecodeError as exc:
        return None, f"invalid_json:{exc.msg}"
    if not isinstance(data, dict):
        return None, "invalid_json:root_not_object"
    return data, None


def _coerce_boundary(code: object) -> ModelFirstBoundary:
    s = str(code or "S").strip().upper()
    try:
        return ModelFirstBoundary(s)
    except ValueError:
        return ModelFirstBoundary.UNRESOLVED


def _coerce_uncertainty(val: object) -> UncertaintyLevel:
    s = str(val or "certain").strip().lower()
    try:
        return UncertaintyLevel(s)
    except ValueError:
        return UncertaintyLevel.AMBIGUOUS


def _run_chat_call(
    provider: SarvamClient,
    *,
    model_id: str,
    system_prompt: str,
    user_prompt: str,
    response_format: dict[str, Any],
    max_tokens: int,
    reasoning_effort: str | None = "none",
    experiment_id: str = "mf_exp",
) -> tuple[dict[str, Any] | None, dict[str, Any], str | None]:
    t0 = time.perf_counter()
    try:
        resp = provider.chat_completion(
            model=model_id,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0.0,
            max_tokens=max_tokens,
            response_format=response_format,
            reasoning_effort=reasoning_effort,
            experiment_id=experiment_id,
        )
    except SarvamProviderError as exc:
        return (
            None,
            {
                "input_tokens": 0,
                "output_tokens": 0,
                "reasoning_tokens": 0,
                "estimated_cost_inr": 0.0,
                "latency_ms": round((time.perf_counter() - t0) * 1000.0, 2),
                "finish_reason": None,
            },
            f"provider_error:{exc.error_type}",
        )
    meta = {
        "input_tokens": resp.usage.input_tokens,
        "output_tokens": resp.usage.output_tokens,
        "reasoning_tokens": resp.reasoning_tokens,
        "estimated_cost_inr": resp.usage.estimated_cost_inr,
        "latency_ms": round((time.perf_counter() - t0) * 1000.0, 2),
        "finish_reason": resp.finish_reason,
    }
    parsed, err = _parse_json_obj(resp.content)
    return parsed, meta, err


def _apply_targeted_edits(
    lines: list[ModelFirstLineResult],
    edits: list[dict[str, Any]],
) -> tuple[int, list[ValidationIssue]]:
    """Apply bounded span-level edits returned by A6 or targeted repair pass."""
    applied = 0
    edit_issues: list[ValidationIssue] = []
    by_lid = {ln.line_id: ln for ln in lines}

    for ed in edits:
        lid = str(ed.get("line_id") or "")
        span_id = str(ed.get("i") or "")
        ln = by_lid.get(lid)
        if ln is None:
            edit_issues.append(
                ValidationIssue(
                    code="repair_unknown_line",
                    severity="warning",
                    line_id=lid,
                    span_id=span_id,
                    detail=f"Edit targeted unknown line '{lid}'.",
                )
            )
            continue
        target_item = next((it for it in ln.items if it.id == span_id), None)
        if target_item is None:
            edit_issues.append(
                ValidationIssue(
                    code="repair_unknown_span",
                    severity="warning",
                    line_id=lid,
                    span_id=span_id,
                    detail=f"Edit targeted unknown span '{span_id}' on '{lid}'.",
                )
            )
            continue
        if "d" in ed and ed["d"] is not None:
            target_item.deva = str(ed["d"])
        if "r" in ed and ed["r"] is not None:
            target_item.roman = str(ed["r"])
        if "b" in ed and ed["b"] is not None:
            target_item.bnd = _coerce_boundary(ed["b"])
        if "v" in ed and ed["v"] is not None:
            target_item.voc = str(ed["v"])
        if "c" in ed and ed["c"] is not None:
            target_item.urdu_corr = str(ed["c"])
        if "e" in ed and ed["e"] is not None:
            target_item.ev = str(ed["e"])
        if "u" in ed and ed["u"] is not None:
            target_item.unc = _coerce_uncertainty(ed["u"])
        target_item.prov = "model_first_verified"
        applied += 1

    # Deterministically reassemble updated lines so Deva/Roman always stay synced to spans.
    for ln in lines:
        if ln.items:
            ln.devanagari, ln.roman = assemble_line_from_items(ln.items)
    return applied, edit_issues


def run_model_first_experiment(
    urdu_text: str,
    *,
    architecture: ArchitectureId,
    provider: SarvamClient | None = None,
    store: LexicalStore | None = None,
    model_id: str = "deepseekv4.1-flash-1017",
    ghazal_context: list[str] | None = None,
    max_tokens: int = 1200,
    max_repairs: int = 1,
    reasoning_effort: str | None = "none",
    a7_base: ArchitectureId = ArchitectureId.A5,
    experimental_model_first: bool = True,
    experiment_id: str = "mf_exp",
) -> ModelFirstResult:
    """Run one isolated A0–A7 experimental configuration on immutable Urdu poetry."""
    if not experimental_model_first:
        raise ValueError("Experimental model-first pathway is disabled by feature flag.")

    norm_lines = urdu_text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    non_empty = [(f"L{idx}", ln) for idx, ln in enumerate(norm_lines, start=1) if ln.strip()]
    if not non_empty:
        return ModelFirstResult(
            architecture=architecture,
            model_id=model_id,
            original=urdu_text,
            devanagari="",
            roman="",
            status="failed",
            validation_issues=[
                ValidationIssue(
                    code="empty_input",
                    severity="error",
                    detail="Input Urdu text contains no non-empty lines.",
                )
            ],
        )

    # A0: Frozen production hybrid baseline (read-only delegation).
    if architecture == ArchitectureId.A0:
        if store is None:
            raise ValueError("A0 baseline requires a LexicalStore instance.")
        mode = PipelineMode.HYBRID if provider is not None else PipelineMode.OFFLINE
        doc = orchestrate_poetry_document(
            urdu_text,
            mode=mode,
            store=store,
            provider=provider,
            model_id=model_id,
            include_diagnostics=False,
            experiment_id=f"{experiment_id}_A0",
        )
        return ModelFirstResult(
            architecture=ArchitectureId.A0,
            model_id=model_id if provider is not None else None,
            prompt_version="a0_frozen_m9_6_3",
            original=doc.original,
            devanagari=doc.devanagari,
            roman=doc.roman,
            status=doc.overall_status,
            unresolved_spans=list(doc.unresolved),
            api_calls=int(doc.metadata.get("api_calls") or 0),
            input_tokens=int(doc.metadata.get("input_tokens") or 0),
            output_tokens=int(doc.metadata.get("output_tokens") or 0),
            reasoning_tokens=int(doc.metadata.get("reasoning_tokens") or 0),
            latency_ms=doc.total_latency_ms,
            estimated_cost_inr=doc.total_estimated_cost_inr,
            metadata={"execution_status": doc.execution_status, "warnings": doc.warnings},
        )

    if provider is None:
        return ModelFirstResult(
            architecture=architecture,
            model_id=model_id,
            prompt_version=MF_PROMPT_VERSIONS[architecture.value],
            original=urdu_text,
            devanagari="",
            roman="",
            status="failed",
            validation_issues=[
                ValidationIssue(
                    code="provider_unavailable",
                    severity="error",
                    detail="No inference provider supplied; refusing silent fallback.",
                )
            ],
        )

    line_ids = [lid for lid, _ in non_empty]
    target_lines = [ln for _, ln in non_empty]
    ctx_lines = ghazal_context if ghazal_context is not None else target_lines
    effective_arch = a7_base if architecture == ArchitectureId.A7 else architecture

    total_in = total_out = total_rsn = api_calls = 0
    total_cost = 0.0
    any_cost = False
    t_start = time.perf_counter()

    def _acc(meta: dict[str, Any]) -> None:
        nonlocal total_in, total_out, total_rsn, api_calls, total_cost, any_cost
        api_calls += 1
        total_in += int(meta.get("input_tokens") or 0)
        total_out += int(meta.get("output_tokens") or 0)
        total_rsn += int(meta.get("reasoning_tokens") or 0)
        c = meta.get("estimated_cost_inr")
        if isinstance(c, (int, float)):
            total_cost += float(c)
            any_cost = True

    # Choose prompt & response schema based on architecture.
    if effective_arch == ArchitectureId.A1:
        sys_prompt = A1_DIRECT_SYSTEM_PROMPT
        resp_fmt = DUAL_SCRIPT_RESPONSE_FORMAT
        user_prompt = build_user_payload(target_lines, line_ids=line_ids)
    elif effective_arch == ArchitectureId.A2:
        sys_prompt = A2_EXPERT_SYSTEM_PROMPT
        resp_fmt = DUAL_SCRIPT_RESPONSE_FORMAT
        user_prompt = build_user_payload(target_lines, line_ids=line_ids)
    elif effective_arch == ArchitectureId.A3:
        sys_prompt = A3_GHAZAL_SHER_SYSTEM_PROMPT
        resp_fmt = DUAL_SCRIPT_RESPONSE_FORMAT
        user_prompt = build_user_payload(target_lines, ghazal_context=ctx_lines, line_ids=line_ids)
    elif effective_arch == ArchitectureId.A4:
        sys_prompt = A4_VOCALISED_SYSTEM_PROMPT
        resp_fmt = A4_VOCALISED_RESPONSE_FORMAT
        user_prompt = build_user_payload(target_lines, ghazal_context=ctx_lines, line_ids=line_ids)
    else:  # A5, A6 (and default A7)
        sys_prompt = A5_ALIGNED_SYSTEM_PROMPT
        resp_fmt = A5_ALIGNED_RESPONSE_FORMAT
        user_prompt = build_user_payload(target_lines, ghazal_context=ctx_lines, line_ids=line_ids)

    if architecture == ArchitectureId.A7:
        sys_prompt = build_a7_system_prompt(sys_prompt)

    parsed, meta, call_err = _run_chat_call(
        provider,
        model_id=model_id,
        system_prompt=sys_prompt,
        user_prompt=user_prompt,
        response_format=resp_fmt,
        max_tokens=max_tokens,
        reasoning_effort=reasoning_effort,
        experiment_id=f"{experiment_id}_{architecture.value}",
    )
    _acc(meta)

    if call_err or parsed is None:
        return ModelFirstResult(
            architecture=architecture,
            model_id=model_id,
            prompt_version=MF_PROMPT_VERSIONS[architecture.value],
            original=urdu_text,
            devanagari="",
            roman="",
            status="failed",
            validation_issues=[
                ValidationIssue(
                    code=call_err or "invalid_response",
                    severity="error",
                    detail="Primary model call failed or returned invalid JSON.",
                )
            ],
            api_calls=api_calls,
            input_tokens=total_in,
            output_tokens=total_out,
            reasoning_tokens=total_rsn,
            latency_ms=round((time.perf_counter() - t_start) * 1000.0, 2),
            estimated_cost_inr=round(total_cost, 6) if any_cost else None,
        )

    raw_lines_out = parsed.get("lines")
    if not isinstance(raw_lines_out, list):
        return ModelFirstResult(
            architecture=architecture,
            model_id=model_id,
            prompt_version=MF_PROMPT_VERSIONS[architecture.value],
            original=urdu_text,
            devanagari="",
            roman="",
            status="failed",
            validation_issues=[
                ValidationIssue(
                    code="missing_lines_array",
                    severity="error",
                    detail="Response JSON omitted 'lines' array.",
                )
            ],
            api_calls=api_calls,
            input_tokens=total_in,
            output_tokens=total_out,
            reasoning_tokens=total_rsn,
            latency_ms=round((time.perf_counter() - t_start) * 1000.0, 2),
            estimated_cost_inr=round(total_cost, 6) if any_cost else None,
        )

    issues: list[ValidationIssue] = []
    line_results: list[ModelFirstLineResult] = []
    if len(raw_lines_out) != len(non_empty):
        issues.append(
            ValidationIssue(
                code="line_count_mismatch",
                severity="error",
                detail=f"Expected {len(non_empty)} lines, got {len(raw_lines_out)}.",
            )
        )

    if effective_arch in {ArchitectureId.A1, ArchitectureId.A2, ArchitectureId.A3}:
        for idx, (lid, orig) in enumerate(non_empty):
            entry = raw_lines_out[idx] if idx < len(raw_lines_out) else {}
            deva = str(entry.get("d") or "") if isinstance(entry, dict) else ""
            rom = str(entry.get("r") or "") if isinstance(entry, dict) else ""
            issues.extend(validate_dual_strings(lid, orig, deva, rom))
            line_results.append(
                ModelFirstLineResult(line_id=lid, original=orig, devanagari=deva, roman=rom)
            )
    elif effective_arch == ArchitectureId.A4:
        for idx, (lid, orig) in enumerate(non_empty):
            entry = raw_lines_out[idx] if idx < len(raw_lines_out) else {}
            toks_raw = entry.get("t") if isinstance(entry, dict) else []
            if not isinstance(toks_raw, list):
                toks_raw = []
            slices = [str(t.get("s") or "") for t in toks_raw if isinstance(t, dict)]
            spans, al_issues = align_spans_in_line(orig, slices)
            for ai in al_issues:
                ai.line_id = lid
            issues.extend(al_issues)
            items: list[ModelFirstSpanItem] = []
            for t_idx, (t_raw, span) in enumerate(
                zip([x for x in toks_raw if isinstance(x, dict)], spans, strict=False), start=1
            ):
                voc = str(t_raw.get("v") or t_raw.get("s") or "")
                deva, rom = render_item_from_vocalisation(voc)
                items.append(
                    ModelFirstSpanItem(
                        id=f"t{t_idx}",
                        src_span=span,
                        src_text=str(t_raw.get("s") or ""),
                        urdu_corr=(str(t_raw["c"]) if t_raw.get("c") else None),
                        voc=voc,
                        deva=deva,
                        roman=rom,
                        bnd=_coerce_boundary(t_raw.get("b")),
                        ev="vocalised_deterministic",
                        unc=_coerce_uncertainty(t_raw.get("u")),
                        prov="model_first_a4",
                    )
                )
            deva_ln, rom_ln = assemble_line_from_items(items)
            lr = ModelFirstLineResult(
                line_id=lid, original=orig, devanagari=deva_ln, roman=rom_ln, items=items
            )
            issues.extend(validate_span_items(lr))
            line_results.append(lr)
    else:  # A5 / A6 / A7(A5)
        for idx, (lid, orig) in enumerate(non_empty):
            entry = raw_lines_out[idx] if idx < len(raw_lines_out) else {}
            items_raw = entry.get("items") if isinstance(entry, dict) else []
            if not isinstance(items_raw, list):
                items_raw = []
            dict_items = [x for x in items_raw if isinstance(x, dict)]
            slices = [str(it.get("s") or "") for it in dict_items]
            spans, al_issues = align_spans_in_line(orig, slices)
            for ai in al_issues:
                ai.line_id = lid
            issues.extend(al_issues)
            items = []
            for t_idx, (it_raw, span) in enumerate(zip(dict_items, spans, strict=False), start=1):
                items.append(
                    ModelFirstSpanItem(
                        id=str(it_raw.get("i") or f"t{t_idx}"),
                        src_span=span,
                        src_text=str(it_raw.get("s") or ""),
                        urdu_corr=(str(it_raw["c"]) if it_raw.get("c") else None),
                        voc=(str(it_raw["v"]) if it_raw.get("v") else None),
                        deva=str(it_raw.get("d") or ""),
                        roman=str(it_raw.get("r") or ""),
                        bnd=_coerce_boundary(it_raw.get("b")),
                        morph=(str(it_raw["m"]) if it_raw.get("m") else None),
                        ev=str(it_raw.get("e") or "context"),
                        unc=_coerce_uncertainty(it_raw.get("u")),
                        prov="model_first_a5",
                    )
                )
            deva_ln, rom_ln = assemble_line_from_items(items)
            lr = ModelFirstLineResult(
                line_id=lid, original=orig, devanagari=deva_ln, roman=rom_ln, items=items
            )
            issues.extend(validate_span_items(lr))
            line_results.append(lr)

    # A6 independent verification pass OR bounded targeted repair pass on validation errors.
    repair_attempts = 0
    error_issues = [i for i in issues if i.severity == "error"]
    should_verify = architecture == ArchitectureId.A6 or (
        architecture == ArchitectureId.A7 and a7_base == ArchitectureId.A6
    )
    needs_repair = (
        bool(error_issues)
        and max_repairs > 0
        and effective_arch
        in {
            ArchitectureId.A4,
            ArchitectureId.A5,
            ArchitectureId.A6,
        }
    )
    if (should_verify or needs_repair) and line_results and any(lr.items for lr in line_results):
        repair_attempts = 1
        repair_payload = json.dumps(
            build_repair_prompt_payload(line_results, issues, ghazal_context=ctx_lines),
            ensure_ascii=False,
            separators=(",", ":"),
        )
        v_parsed, v_meta, v_err = _run_chat_call(
            provider,
            model_id=model_id,
            system_prompt=A6_VERIFY_SYSTEM_PROMPT,
            user_prompt=repair_payload,
            response_format=A6_VERIFY_RESPONSE_FORMAT,
            max_tokens=max_tokens,
            reasoning_effort=reasoning_effort,
            experiment_id=f"{experiment_id}_{architecture.value}_verify",
        )
        _acc(v_meta)
        if not v_err and v_parsed is not None and isinstance(v_parsed.get("edits"), list):
            _apply_targeted_edits(line_results, v_parsed["edits"])
            # Re-validate cleanly after applying targeted edits.
            new_issues: list[ValidationIssue] = []
            for lr in line_results:
                new_issues.extend(validate_span_items(lr))
            issues = new_issues
        else:
            issues.append(
                ValidationIssue(
                    code=v_err or "verify_invalid_response",
                    severity="warning",
                    detail="Verification/repair pass failed; preserving primary validated output.",
                )
            )

    # Reconstruct full document preserving exact original blank lines.
    by_lid = {lr.line_id: lr for lr in line_results}
    deva_lines_out: list[str] = []
    rom_lines_out: list[str] = []
    for idx, orig_ln in enumerate(norm_lines, start=1):
        lid = f"L{idx}"
        if not orig_ln.strip():
            deva_lines_out.append("")
            rom_lines_out.append("")
        elif lid in by_lid:
            deva_lines_out.append(by_lid[lid].devanagari)
            rom_lines_out.append(by_lid[lid].roman)
        else:
            deva_lines_out.append("")
            rom_lines_out.append("")

    unresolved_spans = [
        f"{lr.line_id}:{it.id}:{it.src_text}"
        for lr in line_results
        for it in lr.items
        if it.unc == UncertaintyLevel.UNRESOLVED
    ]
    has_errors = any(i.severity == "error" for i in issues)
    status: str = "partial" if (has_errors or unresolved_spans) else "complete"

    return ModelFirstResult(
        architecture=architecture,
        model_id=model_id,
        prompt_version=MF_PROMPT_VERSIONS[architecture.value],
        original=urdu_text,
        devanagari="\n".join(deva_lines_out),
        roman="\n".join(rom_lines_out),
        lines=line_results,
        status=status,  # type: ignore[arg-type]
        validation_issues=issues,
        repair_attempts=repair_attempts,
        unresolved_spans=unresolved_spans,
        api_calls=api_calls,
        input_tokens=total_in,
        output_tokens=total_out,
        reasoning_tokens=total_rsn,
        latency_ms=round((time.perf_counter() - t_start) * 1000.0, 2),
        estimated_cost_inr=round(total_cost, 6) if any_cost else None,
        metadata={"ghazal_context_lines": len(ctx_lines)},
    )

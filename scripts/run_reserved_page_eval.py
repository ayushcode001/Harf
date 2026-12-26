"""Frozen reserved-page blind evaluation runner (M9.6 preparation).

IMPORTANT: This script is NOT executed on `scan_04.png` during M9.6.
It refuses to run unless the caller explicitly passes `--authorize-blind-run`,
and refuses to overwrite any existing first-pass output directory so the first
blind result stays permanently immutable.

Records full reproducibility metadata (git commit, model IDs, prompt versions,
lexicon counts, OCR provider/params, cold-cache flag, raw OCR, first-pass
uncorrected E2E outputs, provider calls, degradation status, cost & latency).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "backend"))

from app.api.page import split_poetry_into_chunks  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.engine.compact_selector import (  # noqa: E402
    COMPACT_GRAMMAR_PROMPT_VERSION,
)
from app.engine.hybrid_pipeline import PipelineMode, run_hybrid_pipeline  # noqa: E402
from app.linguistics.lexical_store import LexicalStore  # noqa: E402
from app.ocr.base import validate_image_bytes  # noqa: E402
from app.ocr.sarvam_document_ai import SarvamDocumentAiProvider  # noqa: E402
from app.ocr.schemas import PreprocessingVariant  # noqa: E402
from app.providers.sarvam import SarvamClient  # noqa: E402


def _git_commit() -> str:
    try:
        res = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=PROJECT_ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        return res.stdout.strip() or "unknown"
    except OSError:
        return "unknown"


def run_blind_evaluation(
    image_path: Path,
    *,
    out_dir: Path,
    corrected_urdu_file: Path | None,
    cold_cache: bool,
    run_label: str,
) -> None:
    if out_dir.exists() and any(out_dir.iterdir()):
        raise RuntimeError(
            f"Refusing to overwrite existing blind evaluation artifacts in {out_dir}. "
            "Use a new --out-dir for subsequent runs."
        )
    out_dir.mkdir(parents=True, exist_ok=True)

    settings = get_settings()
    if not settings.allow_document_ocr or not settings.allow_live_inference:
        raise RuntimeError(
            "Both ALLOW_DOCUMENT_OCR=true and ALLOW_LIVE_INFERENCE=true are required."
        )

    raw_bytes = image_path.read_bytes()
    img_sha256 = hashlib.sha256(raw_bytes).hexdigest()
    validated = validate_image_bytes(
        raw_bytes,
        filename=image_path.name,
        max_file_bytes=settings.ocr_max_file_bytes,
        max_dimension=settings.ocr_max_dimension,
    )

    store = LexicalStore(PROJECT_ROOT / settings.lexicon_db_path)
    provider = SarvamClient(settings)
    ocr_provider = SarvamDocumentAiProvider(settings)

    t0 = time.perf_counter()
    ocr_doc = ocr_provider.extract_page(validated, variant=PreprocessingVariant.P0)
    (out_dir / "01_raw_ocr.json").write_text(ocr_doc.model_dump_json(indent=2), encoding="utf-8")

    def _run_text_pipeline(source_urdu: str, stage: str) -> dict[str, object]:
        chunks = split_poetry_into_chunks(source_urdu, max_lines=2, max_chars=400)
        chunk_records: list[dict[str, object]] = []
        total_cost = 0.0
        for idx, (s_ln, e_ln, c_txt) in enumerate(chunks):
            if idx > 0:
                time.sleep(0.85)
            res = run_hybrid_pipeline(
                c_txt,
                mode=PipelineMode.HYBRID,
                store=store,
                provider=provider,
                model_id=settings.hybrid_default_model,
                enable_fallback_fix=True,
                include_lexical_meta=True,
                include_grammar_constraints=True,
                enable_mwe_evidence=True,
                enable_morph_hints=True,
                enable_persian_plural=True,
                enable_joint_phrase=settings.enable_contrastive_boundary,
                enable_contrastive_boundary=settings.enable_contrastive_boundary,
                contrastive_model_id=settings.hybrid_default_model,
                max_contrastive_calls=settings.max_contrastive_calls,
                include_diagnostics=False,
                experiment_id=f"blind_{run_label}_{stage}",
            )
            c_cost = float(res.metadata.get("estimated_cost_inr") or 0.0)
            total_cost += c_cost
            chunk_records.append(
                {
                    "chunk_index": idx,
                    "start_line": s_ln,
                    "end_line": e_ln,
                    "original": res.original,
                    "devanagari": res.devanagari,
                    "roman": res.roman,
                    "status": res.status,
                    "execution_status": res.metadata.get("execution_status"),
                    "degraded_reasons": res.metadata.get("degraded_reasons", []),
                    "warnings": res.warnings,
                    "api_calls": res.metadata.get("api_calls", 0),
                    "latency_ms": res.metadata.get("latency_ms", 0.0),
                    "estimated_cost_inr": c_cost,
                }
            )
        payload = {
            "stage": stage,
            "original": "\n\n".join(str(c["original"]) for c in chunk_records),
            "devanagari": "\n\n".join(str(c["devanagari"]) for c in chunk_records),
            "roman": "\n\n".join(str(c["roman"]) for c in chunk_records),
            "chunks": chunk_records,
            "total_estimated_cost_inr": round(total_cost, 6),
        }
        (out_dir / f"02_{stage}.json").write_text(
            json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        return payload

    e2e_urdu = ocr_doc.reconstructed_text.strip() or ocr_doc.raw_text.strip()
    e2e_res = _run_text_pipeline(e2e_urdu, "first_pass_uncorrected_e2e")
    corr_res = None
    if corrected_urdu_file is not None:
        corr_res = _run_text_pipeline(
            corrected_urdu_file.read_text(encoding="utf-8").strip(),
            "human_corrected_urdu",
        )

    manifest = {
        "run_label": run_label,
        "timestamp_utc": datetime.now(UTC).isoformat(),
        "git_commit": _git_commit(),
        "image_filename": image_path.name,
        "image_sha256": img_sha256,
        "cold_cache": cold_cache,
        "ocr_provider": ocr_doc.provider.value,
        "ocr_preprocessing": "P0",
        "ocr_cost_inr": ocr_doc.estimated_cost_inr,
        "hybrid_model_id": settings.hybrid_default_model,
        "prompt_version": COMPACT_GRAMMAR_PROMPT_VERSION,
        "lexicon_l1_count": store.count_entries("L1"),
        "lexicon_l2_count": store.count_entries("L2"),
        "enable_contrastive_boundary": settings.enable_contrastive_boundary,
        "max_contrastive_calls": settings.max_contrastive_calls,
        "total_wall_seconds": round(time.perf_counter() - t0, 2),
        "e2e_cost_inr": e2e_res["total_estimated_cost_inr"],
        "corrected_urdu_cost_inr": corr_res["total_estimated_cost_inr"] if corr_res else None,
        "immutable_note": "First-pass output frozen; never overwrite this directory.",
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(json.dumps(manifest, indent=2))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--image", required=True, help="Path to reserved page PNG/JPEG")
    parser.add_argument("--out-dir", required=True, help="Empty/new gitignored output directory")
    parser.add_argument(
        "--corrected-urdu", default=None, help="Optional human-corrected Urdu UTF-8 file"
    )
    parser.add_argument("--run-label", default="blind_v1")
    parser.add_argument("--cold-cache", action="store_true")
    parser.add_argument("--authorize-blind-run", action="store_true")
    args = parser.parse_args()

    if not args.authorize_blind_run:
        print(
            "REFUSED: pass --authorize-blind-run only after explicit project-owner authorisation.",
            file=sys.stderr,
        )
        sys.exit(2)

    run_blind_evaluation(
        Path(args.image),
        out_dir=Path(args.out_dir),
        corrected_urdu_file=Path(args.corrected_urdu) if args.corrected_urdu else None,
        cold_cache=args.cold_cache,
        run_label=args.run_label,
    )


if __name__ == "__main__":
    main()

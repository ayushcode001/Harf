"""Authorized M9 single-page OCR + end-to-end transliteration runner (local & gitignored).

Strictly processes ONLY owner-authorized scans:
- Primary dev page: scan_03.png
- Secondary pages:  scan_01.png, scan_02.png

scan_04.png is hard-blocked and MUST NEVER be read, preprocessed, or uploaded.
No DOCX, lines.jsonl, review.tsv, or 57-couplet reference files are ever read here.
All outputs stay under gitignored `local_cache/m9_ocr/` and `data/private/m9_page_review/`.
"""

from __future__ import annotations

import argparse
import csv
import html
import json
import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "backend"))

from app.api.page import split_poetry_into_chunks  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.engine.hybrid_pipeline import PipelineMode, run_hybrid_pipeline  # noqa: E402
from app.linguistics.lexical_store import LexicalStore  # noqa: E402
from app.ocr.base import validate_image_bytes  # noqa: E402
from app.ocr.evaluation import compute_ocr_metrics  # noqa: E402
from app.ocr.sarvam_document_ai import SarvamDocumentAiProvider  # noqa: E402
from app.ocr.schemas import OcrDocument, PreprocessingVariant  # noqa: E402
from app.ocr.tesseract_local import TesseractLocalProvider  # noqa: E402
from app.providers.sarvam import SarvamClient  # noqa: E402

SCAN_DIR = PROJECT_ROOT / "data" / "private" / "Harf_Reference"
OUT_CACHE_DIR = PROJECT_ROOT / "local_cache" / "m9_ocr"
REVIEW_DIR = PROJECT_ROOT / "data" / "private" / "m9_page_review"

AUTHORIZED_SCANS = ("scan_03.png", "scan_01.png", "scan_02.png")
FORBIDDEN_SCANS = ("scan_04.png",)
MAX_M9_BUDGET_INR = 25.0


def _assert_authorized(scan_name: str) -> Path:
    if scan_name in FORBIDDEN_SCANS or scan_name not in AUTHORIZED_SCANS:
        raise RuntimeError(f"Scan '{scan_name}' is not authorised for M9 processing.")
    path = SCAN_DIR / scan_name
    if not path.is_file():
        raise FileNotFoundError(f"Missing authorized scan: {path}")
    return path


def _load_spend_ledger(path: Path) -> float:
    if not path.exists():
        return 0.0
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return float(data.get("total_estimated_cost_inr", 0.0))
    except Exception:
        return 0.0


def _save_spend_ledger(path: Path, entry: dict[str, object]) -> float:
    if path.exists():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            data = {"entries": [], "total_estimated_cost_inr": 0.0}
    else:
        data = {"entries": [], "total_estimated_cost_inr": 0.0}
    entries = list(data.get("entries", []))
    entries.append(entry)
    total = round(sum(float(e.get("estimated_cost_inr") or 0.0) for e in entries), 6)
    data["entries"] = entries
    data["total_estimated_cost_inr"] = total
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    return total


def _run_tesseract_sweep(
    scan_name: str, variants: list[PreprocessingVariant], psms: list[int]
) -> list[dict[str, object]]:
    settings = get_settings()
    path = _assert_authorized(scan_name)
    validated = validate_image_bytes(
        path.read_bytes(),
        filename=scan_name,
        max_file_bytes=settings.ocr_max_file_bytes,
        max_dimension=settings.ocr_max_dimension,
    )
    tessdata_dir = PROJECT_ROOT / settings.tessdata_dir
    rows: list[dict[str, object]] = []
    for psm in psms:
        provider = TesseractLocalProvider(
            tessdata_dir=tessdata_dir,
            tesseract_cmd=settings.tesseract_cmd,
            psm=psm,
        )
        for variant in variants:
            doc = provider.extract_page(validated, variant=variant)
            out_file = OUT_CACHE_DIR / f"{path.stem}_tesseract_psm{psm}_{variant.value}.json"
            out_file.write_text(doc.model_dump_json(indent=2), encoding="utf-8")
            page = doc.pages[0] if doc.pages else None
            rows.append(
                {
                    "scan": scan_name,
                    "provider": "tesseract_local",
                    "psm": psm,
                    "variant": variant.value,
                    "status": doc.status.value,
                    "chars": len(doc.raw_text),
                    "words": len(doc.raw_text.split()),
                    "lines": len(page.lines) if page else 0,
                    "excluded": len(page.excluded_lines) if page else 0,
                    "confidence": page.confidence if page else None,
                    "latency_ms": doc.processing_time_ms,
                    "cost_inr": 0.0,
                    "out_file": out_file.name,
                }
            )
    return rows


def _run_sarvam_doc_ai(
    scan_name: str, variants: list[PreprocessingVariant], ledger_path: Path
) -> list[dict[str, object]]:
    settings = get_settings()
    if not settings.allow_document_ocr:
        raise RuntimeError("ALLOW_DOCUMENT_OCR is False in current environment.")
    path = _assert_authorized(scan_name)
    validated = validate_image_bytes(
        path.read_bytes(),
        filename=scan_name,
        max_file_bytes=settings.ocr_max_file_bytes,
        max_dimension=settings.ocr_max_dimension,
    )
    provider = SarvamDocumentAiProvider(settings, poll_interval_seconds=2.0, max_poll_attempts=45)
    rows: list[dict[str, object]] = []
    for variant in variants:
        current_spend = _load_spend_ledger(ledger_path)
        if current_spend + settings.ocr_cost_per_page_inr > MAX_M9_BUDGET_INR:
            raise RuntimeError(
                f"Stopping before exceeding M9 ₹{MAX_M9_BUDGET_INR:.2f} cap "
                f"(current=₹{current_spend:.4f})."
            )
        doc = provider.extract_page(validated, variant=variant)
        out_file = OUT_CACHE_DIR / f"{path.stem}_sarvam_doc_ai_{variant.value}.json"
        out_file.write_text(doc.model_dump_json(indent=2), encoding="utf-8")
        page = doc.pages[0] if doc.pages else None
        cost = float(doc.estimated_cost_inr or 0.0)
        new_total = _save_spend_ledger(
            ledger_path,
            {
                "kind": "doc_ai_parse",
                "scan": scan_name,
                "variant": variant.value,
                "job_id": doc.provider_job_id,
                "estimated_cost_inr": cost,
                "status": doc.status.value,
                "latency_ms": doc.processing_time_ms,
            },
        )
        rows.append(
            {
                "scan": scan_name,
                "provider": "sarvam_doc_ai",
                "variant": variant.value,
                "status": doc.status.value,
                "job_id": doc.provider_job_id,
                "chars": len(doc.raw_text),
                "words": len(doc.raw_text.split()),
                "lines": len(page.lines) if page else 0,
                "blocks": len(page.blocks) if page else 0,
                "excluded": len(page.excluded_lines) if page else 0,
                "couplets": len(page.couplet_groups) if page else 0,
                "warnings": [w.code for w in doc.warnings],
                "latency_ms": doc.processing_time_ms,
                "cost_inr": cost,
                "cumulative_m9_inr": new_total,
                "out_file": out_file.name,
            }
        )
        time.sleep(1.5)
    return rows


def _transliterate_doc(
    doc_path: Path, *, mode: PipelineMode, ledger_path: Path
) -> dict[str, object]:
    settings = get_settings()
    doc = OcrDocument.model_validate_json(doc_path.read_text(encoding="utf-8"))
    db_path = PROJECT_ROOT / settings.lexicon_db_path
    seed_path = PROJECT_ROOT / settings.seed_lexicon_path
    store = LexicalStore(db_path if db_path.exists() else ":memory:")
    if store.count_entries("L1") == 0 and seed_path.exists():
        store.load_seed_json(seed_path)

    provider = SarvamClient(settings) if mode is PipelineMode.HYBRID else None
    text = doc.reconstructed_text.strip() or doc.raw_text.strip()
    chunks = split_poetry_into_chunks(text, max_lines=2, max_chars=400)

    chunk_outputs: list[dict[str, object]] = []
    total_cost = 0.0
    for idx, (s_line, e_line, chunk_text) in enumerate(chunks):
        if idx > 0 and mode is PipelineMode.HYBRID:
            time.sleep(0.8)
        if mode is PipelineMode.HYBRID:
            cur = _load_spend_ledger(ledger_path)
            if cur >= MAX_M9_BUDGET_INR - 0.5:
                raise RuntimeError(
                    f"Approaching M9 budget cap (₹{cur:.4f}); halting hybrid transliteration."
                )
        res = run_hybrid_pipeline(
            chunk_text,
            mode=mode,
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
            experiment_id="m9_page_eval",
        )
        c_cost = float(res.metadata.get("estimated_cost_inr") or 0.0)
        total_cost += c_cost
        if mode is PipelineMode.HYBRID:
            _save_spend_ledger(
                ledger_path,
                {
                    "kind": f"transliterate_{mode.value}",
                    "doc": doc_path.name,
                    "chunk_index": idx,
                    "execution_status": res.metadata.get("execution_status"),
                    "estimated_cost_inr": c_cost,
                },
            )
        chunk_outputs.append(
            {
                "chunk_index": idx,
                "start_line": s_line,
                "end_line": e_line,
                "original": res.original,
                "devanagari": res.devanagari,
                "roman": res.roman,
                "status": res.status,
                "execution_status": res.metadata.get("execution_status"),
                "warnings": res.warnings,
                "unresolved": res.unresolved,
                "estimated_cost_inr": c_cost,
                "latency_ms": res.metadata.get("latency_ms"),
            }
        )

    payload = {
        "source_ocr_file": doc_path.name,
        "scan": doc.filename,
        "ocr_provider": doc.provider.value,
        "preprocessing": doc.preprocessing.variant.value if doc.preprocessing else None,
        "mode": mode.value,
        "original": "\n\n".join(str(c["original"]) for c in chunk_outputs),
        "devanagari": "\n\n".join(str(c["devanagari"]) for c in chunk_outputs),
        "roman": "\n\n".join(str(c["roman"]) for c in chunk_outputs),
        "chunks": chunk_outputs,
        "total_estimated_cost_inr": round(total_cost, 6),
    }
    out_path = OUT_CACHE_DIR / f"{doc_path.stem}_translit_{mode.value}.json"
    out_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return {
        "source_ocr_file": doc_path.name,
        "mode": mode.value,
        "chunks": len(chunk_outputs),
        "statuses": [c["execution_status"] for c in chunk_outputs],
        "unresolved_total": sum(len(c["unresolved"]) for c in chunk_outputs),
        "cost_inr": round(total_cost, 6),
        "out_file": out_path.name,
    }


def _generate_review_artifacts() -> None:
    REVIEW_DIR.mkdir(parents=True, exist_ok=True)
    tsv_path = REVIEW_DIR / "page_review_sheet.tsv"
    html_path = REVIEW_DIR / "comparison_report.html"

    # Collect latest transliteration outputs per scan & provider.
    translit_files = sorted(OUT_CACHE_DIR.glob("*_translit_hybrid.json"))
    sections_html: list[str] = []
    tsv_rows: list[list[str]] = []

    for tf in translit_files:
        data = json.loads(tf.read_text(encoding="utf-8"))
        scan = str(data["scan"])
        ocr_provider = str(data["ocr_provider"])
        prep = str(data.get("preprocessing") or "")
        orig_lines = [ln for ln in str(data["original"]).splitlines() if ln.strip()]
        dev_lines = [ln for ln in str(data["devanagari"]).splitlines() if ln.strip()]
        rom_lines = [ln for ln in str(data["roman"]).splitlines() if ln.strip()]

        # Compare against best Tesseract baseline for the same scan if present.
        tess_note = ""
        if ocr_provider == "sarvam_doc_ai":
            tess_candidates = sorted(
                OUT_CACHE_DIR.glob(f"{Path(scan).stem}_tesseract_psm6_P2.json")
            )
            if tess_candidates:
                tdoc = OcrDocument.model_validate_json(
                    tess_candidates[0].read_text(encoding="utf-8")
                )
                metrics = compute_ocr_metrics(str(data["original"]), tdoc.raw_text)
                tess_note = (
                    f"vs Tesseract P2: CER_norm={metrics.cer_normalized}, "
                    f"WER_norm={metrics.wer_normalized}"
                )

        row_html_parts: list[str] = []
        n = max(len(orig_lines), len(dev_lines), len(rom_lines))
        for i in range(n):
            u = orig_lines[i] if i < len(orig_lines) else ""
            d = dev_lines[i] if i < len(dev_lines) else ""
            r = rom_lines[i] if i < len(rom_lines) else ""
            tsv_rows.append([scan, ocr_provider, prep, f"L{i + 1:02d}", u, "", d, r, "", ""])
            row_html_parts.append(
                f"<tr>"
                f"<td class='idx'>{i + 1}</td>"
                f"<td class='ur' dir='rtl' lang='ur'>{html.escape(u)}</td>"
                f"<td class='dev' lang='hi'>{html.escape(d)}</td>"
                f"<td class='rom'>{html.escape(r)}</td>"
                f"</tr>"
            )

        sections_html.append(
            f"<section>"
            f"<h2>{html.escape(scan)} — {html.escape(ocr_provider)} ({html.escape(prep)})</h2>"
            f"<p class='meta'>Cost: ₹{data.get('total_estimated_cost_inr', 0):.6f} ex-GST"
            f"{(' · ' + html.escape(tess_note)) if tess_note else ''}</p>"
            f"<table><thead><tr><th>#</th><th>Extracted Urdu</th>"
            f"<th>Devanagari (M8 Hybrid)</th><th>Roman Urdu (M8 Hybrid)</th></tr></thead>"
            f"<tbody>{''.join(row_html_parts)}</tbody></table>"
            f"</section>"
        )

    # Write UTF-8 with BOM so Excel renders Urdu/Devanagari cleanly.
    with tsv_path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f, delimiter="\t")
        writer.writerow(
            [
                "scan",
                "ocr_provider",
                "preprocessing",
                "line_id",
                "extracted_urdu",
                "corrected_urdu_owner",
                "devanagari_m8_hybrid",
                "roman_m8_hybrid",
                "error_bucket",
                "reviewer_notes",
            ]
        )
        writer.writerows(tsv_rows)

    doc_html = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Harf M9 — Private Local 3-Script Comparison Report</title>
<style>
  body {{
    font-family: Georgia, serif; background: #f8f5ef; color: #1f1b18;
    max-width: 1200px; margin: 2rem auto; padding: 0 1.5rem;
  }}
  h1 {{ font-size: 1.75rem; margin-bottom: 0.25rem; color: #5b1d22; }}
  .notice {{
    font-size: 0.9rem; color: #5c534c; border-left: 3px solid #5b1d22;
    padding-left: 0.75rem; margin-bottom: 2rem;
  }}
  section {{
    background: #fffdf9; border: 1px solid #e2d9cb; padding: 1.25rem; margin-bottom: 2rem;
  }}
  h2 {{ font-size: 1.15rem; margin: 0 0 0.25rem; }}
  .meta {{ font-size: 0.85rem; color: #6b6158; margin: 0 0 1rem; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 0.95rem; }}
  th, td {{
    border-bottom: 1px solid #ebe4d8; padding: 0.6rem 0.5rem;
    vertical-align: top; text-align: left;
  }}
  th {{ font-size: 0.8rem; text-transform: uppercase; letter-spacing: 0.04em; color: #6b6158; }}
  .ur {{
    font-family: 'Noto Nastaliq Urdu', 'Jameel Noori Nastaleeq', serif;
    font-size: 1.25rem; line-height: 2.2; text-align: right;
  }}
  .dev {{ font-family: 'Noto Serif Devanagari', serif; font-size: 1.05rem; line-height: 1.7; }}
  .rom {{ font-family: 'EB Garamond', Georgia, serif; font-size: 1.05rem; line-height: 1.6; }}
  .idx {{ color: #8c8277; width: 2rem; }}
</style>
</head>
<body>
<h1>Harf M9 — Local Page-to-Poetry Comparison (Private)</h1>
<p class="notice">Gitignored local review artifact covering ONLY owner-authorized scans
(scan_03, scan_01, scan_02). scan_04 was strictly reserved and untouched.
Do not commit or share raw screenshots publicly.</p>
{"".join(sections_html) or "<p>No transliteration outputs found yet.</p>"}
</body>
</html>
"""
    html_path.write_text(doc_html, encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "action", choices=["tesseract-sweep", "sarvam-doc-ai", "transliterate", "report"]
    )
    parser.add_argument("--scans", nargs="*", default=["scan_03.png"])
    parser.add_argument("--variants", nargs="*", default=["P0", "P1", "P2", "P3", "P4", "P5"])
    parser.add_argument("--psms", nargs="*", type=int, default=[6, 4])
    parser.add_argument("--ocr-files", nargs="*", default=[])
    parser.add_argument("--mode", choices=["offline", "hybrid"], default="hybrid")
    args = parser.parse_args()

    OUT_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    ledger_path = OUT_CACHE_DIR / "m9_spend_ledger.json"

    if args.action == "tesseract-sweep":
        variants = [PreprocessingVariant(v) for v in args.variants]
        all_rows = []
        for scan in args.scans:
            all_rows.extend(_run_tesseract_sweep(scan, variants, args.psms))
        print(json.dumps(all_rows, indent=2))
    elif args.action == "sarvam-doc-ai":
        variants = [PreprocessingVariant(v) for v in args.variants]
        all_rows = []
        for scan in args.scans:
            all_rows.extend(_run_sarvam_doc_ai(scan, variants, ledger_path))
        print(json.dumps(all_rows, indent=2))
    elif args.action == "transliterate":
        results = []
        for fname in args.ocr_files:
            results.append(
                _transliterate_doc(
                    OUT_CACHE_DIR / fname, mode=PipelineMode(args.mode), ledger_path=ledger_path
                )
            )
        print(json.dumps(results, indent=2))
    elif args.action == "report":
        _generate_review_artifacts()
        print(json.dumps({"review_dir": str(REVIEW_DIR), "status": "generated"}, indent=2))


if __name__ == "__main__":
    main()

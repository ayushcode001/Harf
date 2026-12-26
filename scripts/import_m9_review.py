"""Import owner-approved M9 review workbook into gitignored gold_v1.jsonl (M9.5).

Uses Python stdlib zipfile + ElementTree (zero extra dependencies).
Preserves Harf_M9_Review.xlsx unchanged and never sends reference data externally.
"""

from __future__ import annotations

import hashlib
import json
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
REVIEW_DIR = PROJECT_ROOT / "data" / "private" / "m9_page_review"
WORKBOOK_PATH = REVIEW_DIR / "Harf_M9_Review.xlsx"
OUT_GOLD_PATH = REVIEW_DIR / "gold_v1.jsonl"
M9_OCR_DIR = PROJECT_ROOT / "local_cache" / "m9_ocr"

NS = {"s": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}


def _read_cell_text(cell: ET.Element, shared_strings: list[str]) -> str:
    t = cell.attrib.get("t")
    v_el = cell.find("s:v", NS)
    is_el = cell.find("s:is", NS)
    if t == "s" and v_el is not None and v_el.text is not None:
        return shared_strings[int(v_el.text)]
    if t == "inlineStr" and is_el is not None:
        return "".join(x.text or "" for x in is_el.findall(".//s:t", NS))
    if v_el is not None and v_el.text is not None:
        return v_el.text
    return ""


def _load_m9_engine_outputs() -> dict[tuple[str, str], dict[str, str]]:
    """Map (page_num_2d, line_id_L01) -> existing M9 engine Urdu/Devanagari/Roman & chunk status."""
    mapping: dict[tuple[str, str], dict[str, str]] = {}
    for page_num in ("01", "02", "03"):
        path = M9_OCR_DIR / f"scan_{page_num}_sarvam_doc_ai_P0_translit_hybrid.json"
        if not path.exists():
            continue
        data = json.loads(path.read_text(encoding="utf-8"))
        # Build per-line lookup preserving chunk execution_status and warnings.
        line_meta: list[dict[str, str]] = []
        for chunk in data.get("chunks", []):
            u_lines = [ln for ln in str(chunk.get("original", "")).splitlines() if ln.strip()]
            d_lines = [ln for ln in str(chunk.get("devanagari", "")).splitlines() if ln.strip()]
            r_lines = [ln for ln in str(chunk.get("roman", "")).splitlines() if ln.strip()]
            exec_status = str(chunk.get("execution_status") or chunk.get("status") or "")
            warnings_json = json.dumps(chunk.get("warnings", []), ensure_ascii=False)
            n = max(len(u_lines), len(d_lines), len(r_lines))
            for i in range(n):
                line_meta.append(
                    {
                        "m9_input_urdu": u_lines[i] if i < len(u_lines) else "",
                        "m9_devanagari": d_lines[i] if i < len(d_lines) else "",
                        "m9_roman": r_lines[i] if i < len(r_lines) else "",
                        "m9_chunk_index": str(chunk.get("chunk_index", "")),
                        "m9_execution_status": exec_status,
                        "m9_chunk_warnings": warnings_json,
                    }
                )
        for idx, meta in enumerate(line_meta, start=1):
            mapping[(page_num, f"L{idx:02d}")] = meta
    return mapping


def import_workbook() -> dict[str, object]:
    if not WORKBOOK_PATH.is_file():
        raise FileNotFoundError(f"Missing workbook: {WORKBOOK_PATH}")

    raw_bytes = WORKBOOK_PATH.read_bytes()
    wb_sha256 = hashlib.sha256(raw_bytes).hexdigest()

    m9_map = _load_m9_engine_outputs()
    records: list[dict[str, object]] = []
    seen_ids: set[str] = set()

    with zipfile.ZipFile(WORKBOOK_PATH) as zf:
        shared_strings: list[str] = []
        if "xl/sharedStrings.xml" in zf.namelist():
            sr = ET.fromstring(zf.read("xl/sharedStrings.xml"))
            for si in sr.findall("s:si", NS):
                shared_strings.append("".join(t.text or "" for t in si.findall(".//s:t", NS)))

        ws = ET.fromstring(zf.read("xl/worksheets/sheet1.xml"))
        rows = ws.findall(".//s:sheetData/s:row", NS)
        if len(rows) < 4:
            raise ValueError(f"Unexpected workbook row count: {len(rows)}")

        for r in rows[3:]:
            cols: dict[str, str] = {}
            for c in r.findall("s:c", NS):
                ref = c.attrib.get("r", "")
                col = "".join(ch for ch in ref if ch.isalpha())
                cols[col] = _read_cell_text(c, shared_strings)

            page_line = cols.get("A", "").strip()
            if not page_line:
                continue
            if "•" not in page_line:
                raise ValueError(f"Invalid page•line identifier: {page_line!r}")

            page_part, line_part = [p.strip() for p in page_line.split("•", 1)]
            if page_part not in {"01", "02", "03"}:
                raise ValueError(f"Unexpected page id (scan_04 forbidden): {page_part!r}")

            sample_id = f"scan_{page_part}_{line_part}"
            if sample_id in seen_ids:
                raise ValueError(f"Duplicate sample_id: {sample_id}")
            seen_ids.add(sample_id)

            pair_id = cols.get("J", "").strip()
            is_dedication = pair_id.lower() == "dedication"
            m9_info = m9_map.get((page_part, line_part), {})

            records.append(
                {
                    "schema_version": "m9_5_gold_v1",
                    "sample_id": sample_id,
                    "page": f"scan_{page_part}",
                    "line_id": line_part,
                    "pair_id": pair_id,
                    "couplet_id": None if is_dedication else f"scan_{page_part}_{pair_id}",
                    "is_dedication": is_dedication,
                    "include_in_poetry_metrics": not is_dedication,
                    "split": "dev_human_reviewed",
                    "raw_ocr_urdu": cols.get("B", "").strip(),
                    "approved_urdu": cols.get("C", "").strip(),
                    "m9_devanagari": m9_info.get("m9_devanagari", ""),
                    "approved_devanagari": cols.get("D", "").strip(),
                    "m9_roman": m9_info.get("m9_roman", ""),
                    "approved_roman": cols.get("E", "").strip(),
                    "m9_execution_status": m9_info.get("m9_execution_status", ""),
                    "m9_chunk_index": m9_info.get("m9_chunk_index", ""),
                    "m9_chunk_warnings": json.loads(m9_info.get("m9_chunk_warnings", "[]")),
                    "review_focus": cols.get("F", "").strip(),
                    "editorial_note": cols.get("G", "").strip(),
                    "workbook_owner_decision": cols.get("H", "").strip(),
                    "owner_notes": cols.get("I", "").strip(),
                    "owner_approval_status": "owner_approved_editorial_proposal",
                    "approval_provenance": (
                        "Proposed editorial readings in Harf_M9_Review.xlsx reviewed and "
                        "explicitly approved by the project owner for M9.5 (2026-12-26). "
                        "Workbook dropdown column H may still read Pending/blank because "
                        "approval was communicated subsequently; original workbook preserved."
                    ),
                    "source_workbook": "Harf_M9_Review.xlsx",
                    "source_workbook_sha256": wb_sha256,
                }
            )

    # Validate exact expected inventory.
    poetic = [rec for rec in records if not rec["is_dedication"]]
    dedications = [rec for rec in records if rec["is_dedication"]]
    couplets = {str(rec["couplet_id"]) for rec in poetic}
    if len(records) != 33 or len(poetic) != 32 or len(dedications) != 1 or len(couplets) != 16:
        raise AssertionError(
            f"Inventory mismatch: total={len(records)} poetic={len(poetic)} "
            f"dedications={len(dedications)} couplets={len(couplets)}"
        )

    # Verify workbook unchanged before writing output.
    if hashlib.sha256(WORKBOOK_PATH.read_bytes()).hexdigest() != wb_sha256:
        raise RuntimeError("Source workbook checksum changed unexpectedly!")

    OUT_GOLD_PATH.write_text(
        "\n".join(json.dumps(rec, ensure_ascii=False) for rec in records) + "\n",
        encoding="utf-8",
    )

    page_counts: dict[str, dict[str, int]] = {}
    for rec in records:
        pg = str(rec["page"])
        entry = page_counts.setdefault(pg, {"total": 0, "poetic": 0, "dedication": 0})
        entry["total"] += 1
        if rec["is_dedication"]:
            entry["dedication"] += 1
        else:
            entry["poetic"] += 1

    wb_decisions: dict[str, int] = {}
    for rec in records:
        dec = str(rec["workbook_owner_decision"]) or "<blank>"
        wb_decisions[dec] = wb_decisions.get(dec, 0) + 1

    ocr_diffs = sum(1 for r in records if r["raw_ocr_urdu"] != r["approved_urdu"])
    missing_m9 = sum(1 for r in records if not r["m9_devanagari"] or not r["m9_roman"])

    return {
        "status": "ok",
        "output_path": str(OUT_GOLD_PATH),
        "workbook_sha256": wb_sha256,
        "total_rows": len(records),
        "poetic_lines": len(poetic),
        "couplets": len(couplets),
        "dedications": len(dedications),
        "pages": page_counts,
        "workbook_dropdown_values": wb_decisions,
        "ocr_vs_approved_urdu_changed_lines": ocr_diffs,
        "missing_m9_joined_rows": missing_m9,
    }


if __name__ == "__main__":
    try:
        summary = import_workbook()
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
    print(json.dumps(summary, indent=2))

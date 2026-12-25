"""Deterministic local adapter for the private Harf_Reference pack.

Never mutates, overwrites, or uploads source files. Structural validation
never promotes supplied references to human-verified gold status.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections import defaultdict
from pathlib import Path

from evaluation.schemas.dataset import (
    HarfBenchDataset,
    HarfBenchReviewStatus,
    HarfBenchSample,
    HarfBenchSplit,
    MisraAnnotation,
    PermissionStatus,
)

# Entire poem groups inspected during M2 are permanently development-only
# so sibling couplets from the same ghazal can never leak into held-out tests.
INSPECTED_DEV_POEM_GROUPS = frozenset({"S07", "S09", "G02", "G04"})
REQUIRED_SOURCE_KEYS = ("id", "group", "urdu", "devanagari", "roman", "source_paragraphs")

_DOUBLE_VOWEL_RE = re.compile(r"(aa|ii|uu)")
_RETROFLEX_CASE_RE = re.compile(r"(?<![A-Za-z])[DTR]|[DTR](?=[a-zāīūñ])|[ḌṬṚ]")
_COMPOUND_HYPHEN_RE = re.compile(r"-(?!e-|o-)")
_TAKHALLUS_RE = re.compile(r"\u0614")
_HAMZA_RE = re.compile(r"[\u0621\u0624\u0626\u0654\u06C2]")
_PERSO_ARABIC_RE = re.compile(r"[\u0600-\u06FF]")


def sha256_file(path: Path) -> str:
    """Compute SHA-256 hex digest of a file."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _detect_review_flags(
    line_id: str,
    urdu: str,
    devanagari: str,
    roman: str,
    existing_flags: list[str],
) -> list[str]:
    flags = set(existing_flags)
    if line_id == "S07-C01-L1":
        flags.add("manual_reading_check")
        flags.add("suspicious_roman_reading")
    if _DOUBLE_VOWEL_RE.search(roman):
        flags.add("double_vowel_variant")
    if _RETROFLEX_CASE_RE.search(roman):
        flags.add("roman_case_ambiguity")
    if len(re.findall(r"-e-", roman)) != len(re.findall(r"-ए-", devanagari)):
        flags.add("izafat_mismatch")
    if len(re.findall(r"-o-", roman)) != len(re.findall(r"-ओ-", devanagari)):
        flags.add("atf_mismatch")
    if _COMPOUND_HYPHEN_RE.search(roman):
        flags.add("compound_ambiguity")
    if _PERSO_ARABIC_RE.search(devanagari) or _PERSO_ARABIC_RE.search(roman):
        flags.add("unexpected_script_character")
    if _TAKHALLUS_RE.search(urdu):
        flags.add("takhallus_mark")
    if _HAMZA_RE.search(urdu):
        flags.add("hamza_form")
    if "\u0646" in urdu and "\u06ba" not in urdu and ("ñ" in roman or "ँ" in devanagari):
        flags.add("uncertain_nasalisation")
    if (urdu.count("،") != devanagari.count(",")) or (urdu.count("؟") != roman.count("?")):
        flags.add("punctuation_difference")
    return sorted(flags)


def load_private_reference_dataset(
    lines_path: Path,
    *,
    dataset_id: str = "harf_reference_private_v1",
) -> HarfBenchDataset:
    """Adapt private `lines.jsonl` into a deterministic `HarfBenchDataset`.

    Verifies source checksum before and after reading so original files cannot
    be altered silently.
    """
    if not lines_path.exists():
        raise FileNotFoundError(f"Private reference file not found: {lines_path}")

    checksum_before = sha256_file(lines_path)
    raw_text = lines_path.read_text(encoding="utf-8")
    rows: list[dict[str, object]] = []
    seen_ids: set[str] = set()

    for line_no, raw_line in enumerate(raw_text.splitlines(), start=1):
        if not raw_line.strip():
            continue
        row = json.loads(raw_line)
        missing = [k for k in REQUIRED_SOURCE_KEYS if k not in row]
        if missing:
            raise ValueError(f"Line {line_no}: missing required fields {missing}")
        lid = str(row["id"])
        if lid in seen_ids:
            raise ValueError(f"Duplicate line ID detected: {lid}")
        seen_ids.add(lid)
        rows.append(row)

    grouped: dict[str, list[dict[str, object]]] = defaultdict(list)
    for row in rows:
        lid = str(row["id"])
        match = re.match(r"^([SG]\d+)-(C\d+)-(L\d+)$", lid)
        if not match:
            raise ValueError(f"Unexpected line ID format: {lid}")
        group_id, couplet_id, _ = match.groups()
        sher_id = f"{group_id}-{couplet_id}"
        grouped[sher_id].append(row)

    samples: list[HarfBenchSample] = []
    for sher_id in sorted(grouped):
        sher_rows = grouped[sher_id]
        labels = [str(r["id"]).rsplit("-", 1)[1] for r in sher_rows]
        if labels != ["L1", "L2"]:
            raise ValueError(f"Couplet {sher_id} must contain ordered [L1, L2], got {labels}.")

        group_id = str(sher_rows[0]["group"])
        misras: list[MisraAnnotation] = []
        sample_flags: set[str] = set()
        for idx, r in enumerate(sher_rows, start=1):
            lid = str(r["id"])
            urdu = str(r["urdu"])
            deva = str(r["devanagari"])
            rom = str(r["roman"])
            existing = [str(f) for f in (r.get("review_flags") or [])]
            flags = _detect_review_flags(lid, urdu, deva, rom, existing)
            sample_flags.update(flags)
            misras.append(
                MisraAnnotation(
                    line_id=lid,
                    order=idx,
                    raw_urdu=urdu,
                    supplied_devanagari=deva,
                    supplied_roman=rom,
                    source_paragraphs=[int(p) for p in (r.get("source_paragraphs") or [])],
                    review_flags=flags,
                )
            )

        is_dev = group_id in INSPECTED_DEV_POEM_GROUPS
        needs_review = bool(
            sample_flags
            & {
                "manual_reading_check",
                "suspicious_roman_reading",
                "izafat_mismatch",
                "atf_mismatch",
                "unexpected_script_character",
                "double_vowel_variant",
                "roman_case_ambiguity",
            }
        )
        status = (
            HarfBenchReviewStatus.NEEDS_REVIEW if needs_review else HarfBenchReviewStatus.UNREVIEWED
        )

        samples.append(
            HarfBenchSample(
                sample_id=sher_id,
                poem_group_id=group_id,
                source_id="harf_reference_docx",
                source_provenance="private_reference_pack:Harf_Reference/lines.jsonl",
                permission_status=PermissionStatus.PRIVATE_REVIEW_ONLY,
                split=HarfBenchSplit.DEVELOPMENT if is_dev else HarfBenchSplit.UNASSIGNED,
                sher_id=sher_id,
                misra_ids=[m.line_id for m in misras],
                raw_urdu="\n".join(m.raw_urdu for m in misras),
                misras=misras,
                supplied_devanagari="\n".join(m.supplied_devanagari or "" for m in misras),
                supplied_roman="\n".join(m.supplied_roman or "" for m in misras),
                linguistic_phenomena=sorted(sample_flags),
                annotation_status=status,
                review_provenance="unreviewed_supplied_reference",
            )
        )

    checksum_after = sha256_file(lines_path)
    if checksum_before != checksum_after:
        raise RuntimeError(f"Source file changed during adaptation: {lines_path}")

    return HarfBenchDataset(
        dataset_id=dataset_id,
        source_checksum_sha256=checksum_before,
        description=(
            "Adapted from private Harf_Reference/lines.jsonl (all unreviewed/needs_review)."
        ),
        is_synthetic=False,
        samples=samples,
    )


def save_dataset_json(dataset: HarfBenchDataset, output_path: Path) -> None:
    """Write deterministic UTF-8 JSON for a HarfBenchDataset."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(dataset.model_dump(mode="json"), ensure_ascii=False, indent=2) + "\n"
    output_path.write_text(payload, encoding="utf-8")


def load_dataset_json(input_path: Path) -> HarfBenchDataset:
    """Load and validate a HarfBenchDataset JSON file."""
    data = json.loads(input_path.read_text(encoding="utf-8"))
    return HarfBenchDataset.model_validate(data)

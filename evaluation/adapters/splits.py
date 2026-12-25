"""Deterministic duplicate detection, near-duplicate warnings, and split auditing."""

from __future__ import annotations

import hashlib
import re
import unicodedata
from collections import defaultdict
from dataclasses import dataclass, field

from evaluation.schemas.dataset import HarfBenchDataset, HarfBenchSplit

_DIACRITICS_RE = re.compile(r"[\u064B-\u065F\u0670\u0614]")
_PUNCT_RE = re.compile(r"[،؛؟.,!?:;\"'()\[\]{}\-—–]")


def normalise_for_dup_check(text: str) -> str:
    """Normalised Urdu string strictly for duplicate/near-duplicate detection."""
    norm = unicodedata.normalize("NFC", text)
    norm = norm.replace("\u064a", "\u06cc").replace("\u0643", "\u06a9")
    norm = _DIACRITICS_RE.sub("", norm)
    norm = _PUNCT_RE.sub(" ", norm)
    return " ".join(norm.split())


def _token_jaccard(a: str, b: str) -> float:
    sa = set(a.split())
    sb = set(b.split())
    if not sa and not sb:
        return 1.0
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / len(sa | sb)


@dataclass
class SplitAuditResult:
    """Structured findings from duplicate & poem-level leakage inspection."""

    exact_duplicate_groups: list[list[str]] = field(default_factory=list)
    normalised_duplicate_groups: list[list[str]] = field(default_factory=list)
    near_duplicate_pairs: list[tuple[str, str, float]] = field(default_factory=list)
    poem_group_split_leaks: dict[str, list[str]] = field(default_factory=dict)
    dev_fixture_overlaps: list[str] = field(default_factory=list)
    split_counts: dict[str, int] = field(default_factory=dict)

    @property
    def has_leakage(self) -> bool:
        return bool(self.poem_group_split_leaks or self.dev_fixture_overlaps)


def audit_dataset_splits(
    dataset: HarfBenchDataset,
    *,
    dev_fixture_texts: list[str] | None = None,
    near_dup_threshold: float = 0.75,
) -> SplitAuditResult:
    """Check poem-level isolation, exact/normalised duplicates, and near-duplicates."""
    result = SplitAuditResult()
    exact_map: dict[str, list[str]] = defaultdict(list)
    norm_map: dict[str, list[str]] = defaultdict(list)
    group_splits: dict[str, set[str]] = defaultdict(set)
    split_counts: dict[str, int] = defaultdict(int)
    norm_by_id: dict[str, str] = {}

    dev_norms = {normalise_for_dup_check(t) for t in (dev_fixture_texts or []) if t.strip()}

    for sample in dataset.samples:
        split_counts[sample.split.value] += 1
        group_splits[sample.poem_group_id].add(sample.split.value)

        exact_map[sample.raw_urdu].append(sample.sample_id)
        norm_text = normalise_for_dup_check(sample.raw_urdu)
        norm_by_id[sample.sample_id] = norm_text
        norm_map[norm_text].append(sample.sample_id)

        if norm_text in dev_norms and sample.split == HarfBenchSplit.HELD_OUT_TEST:
            result.dev_fixture_overlaps.append(sample.sample_id)

    result.split_counts = dict(sorted(split_counts.items()))
    result.exact_duplicate_groups = [sorted(ids) for ids in exact_map.values() if len(ids) > 1]
    result.normalised_duplicate_groups = [sorted(ids) for ids in norm_map.values() if len(ids) > 1]
    result.poem_group_split_leaks = {
        gid: sorted(splits) for gid, splits in sorted(group_splits.items()) if len(splits) > 1
    }

    sample_ids = sorted(norm_by_id)
    for i, id_a in enumerate(sample_ids):
        for id_b in sample_ids[i + 1 :]:
            if norm_by_id[id_a] == norm_by_id[id_b]:
                continue
            sim = _token_jaccard(norm_by_id[id_a], norm_by_id[id_b])
            if sim >= near_dup_threshold:
                result.near_duplicate_pairs.append((id_a, id_b, round(sim, 4)))

    return result


def assign_group_splits(
    dataset: HarfBenchDataset,
    *,
    held_out_fraction: float = 0.4,
    seed: str = "harfbench_v1",
) -> HarfBenchDataset:
    """Assign deterministic poem-group splits without splitting couplets of one poem.

    Preserves existing `development` assignments (e.g., inspected dev examples).
    """
    if not (0.0 <= held_out_fraction <= 1.0):
        raise ValueError("held_out_fraction must be between 0.0 and 1.0.")

    updated_samples = [s.model_copy(deep=True) for s in dataset.samples]
    locked_dev_groups = {
        s.poem_group_id for s in updated_samples if s.split == HarfBenchSplit.DEVELOPMENT
    }

    assignable_groups = sorted(
        {s.poem_group_id for s in updated_samples if s.poem_group_id not in locked_dev_groups}
    )

    def _bucket(group_id: str) -> float:
        digest = hashlib.sha256(f"{seed}:{group_id}".encode()).digest()
        return int.from_bytes(digest[:8], "big") / (2**64)

    group_assignment: dict[str, HarfBenchSplit] = {}
    for gid in assignable_groups:
        group_assignment[gid] = (
            HarfBenchSplit.HELD_OUT_TEST
            if _bucket(gid) < held_out_fraction
            else HarfBenchSplit.DEVELOPMENT
        )

    for sample in updated_samples:
        if sample.poem_group_id in locked_dev_groups:
            sample.split = HarfBenchSplit.DEVELOPMENT
        else:
            sample.split = group_assignment[sample.poem_group_id]

    return dataset.model_copy(update={"samples": updated_samples})

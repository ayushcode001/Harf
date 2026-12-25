"""Strict skeleton validator for E3 vocalised Urdu reconstruction."""

from __future__ import annotations

from dataclasses import dataclass

from app.linguistics.unicode_utils import VOCALISATION_MARKS, consonantal_skeleton


@dataclass(frozen=True)
class VocalisationCheckResult:
    """Validation outcome ensuring vocalisation only adds permitted diacritics."""

    valid: bool
    reason: str | None = None


def validate_vocalised_token(
    original_surface: str, proposed_vocalised: str
) -> VocalisationCheckResult:
    """Verify `proposed_vocalised` keeps the exact base-letter skeleton & existing marks."""
    if not proposed_vocalised.strip():
        return VocalisationCheckResult(False, "empty_vocalised_token")

    orig_skel = consonantal_skeleton(original_surface)
    prop_skel = consonantal_skeleton(proposed_vocalised)
    if orig_skel != prop_skel:
        return VocalisationCheckResult(
            False,
            f"consonantal_skeleton_changed:{orig_skel!r}->{prop_skel!r}",
        )

    # Check existing explicit meaningful diacritics in original are not deleted.
    for mark in VOCALISATION_MARKS:
        if original_surface.count(mark) > proposed_vocalised.count(mark):
            return VocalisationCheckResult(
                False,
                f"explicit_diacritic_removed:U+{ord(mark):04X}",
            )

    return VocalisationCheckResult(True)

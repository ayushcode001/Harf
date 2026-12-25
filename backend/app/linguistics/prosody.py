"""M6.9 — Optional clean-room known-Bahr DP compatibility matcher (P2 experimental).

No GPL-3.0 code copied (`aruuz-nigar` NOT vendored).
Accepts explicitly supplied target metre patterns (`=` short, `-` long) and
aligns candidate syllabic weight sequences via dynamic programming.

Important caveats:
  - Never infers Bahr from the same reading it validates (no circularity).
  - Two legitimate readings with identical weights (e.g. a/i/u) cannot be separated.
  - Never forces free verse into classical metre.
"""

from __future__ import annotations

from dataclasses import dataclass

# Small reference set of common classical Urdu Bahr patterns (`=` short, `-` long).
# Supplied ONLY when the user or gold annotation explicitly identifies the metre.
KNOWN_BAHRS: dict[str, str] = {
    "mutaqarib_musamman_salim": "=--=--=--=--",
    "ramal_musamman_mahzuf": "-=-- -=-- -=-- -=-".replace(" ", ""),
    "hazaj_musamman_salim": "=---=---=---=---",
    "mujtass_musamman_makhbun_mahzuf": "=-==-==--==-=",
}

# Permissible flexible substitutions: vowel-final or nasalised syllables can
# legitimately act as short or long (`?` wildcard weight).
VALID_WEIGHTS = frozenset({"=", "-", "?"})


@dataclass(frozen=True)
class MetreAlignmentResult:
    """Result of aligning candidate syllabic weight strings against a known Bahr."""

    target_bahr: str
    target_pattern: str
    candidate_weights: str
    compatible: bool
    alignment_distance: int
    status: str  # 'compatible' | 'incompatible' | 'unsupported' | 'unresolved'
    reason: str | None = None


def _dp_alignment_distance(candidate: str, target: str) -> int:
    """Edit distance where `?` (flexible weight) matches either `=` or `-` at cost 0."""
    n = len(candidate)
    m = len(target)
    dp = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(1, n + 1):
        dp[i][0] = i
    for j in range(1, m + 1):
        dp[0][j] = j

    for i in range(1, n + 1):
        ci = candidate[i - 1]
        for j in range(1, m + 1):
            tj = target[j - 1]
            sub = 0 if (ci == tj or ci == "?" or tj == "?") else 1
            dp[i][j] = min(
                dp[i - 1][j - 1] + sub,
                dp[i - 1][j] + 1,
                dp[i][j - 1] + 1,
            )
    return dp[n][m]


def check_known_bahr_compatibility(
    candidate_weights: str,
    target_bahr: str | None,
    *,
    max_distance: int = 0,
) -> MetreAlignmentResult:
    """Check whether `candidate_weights` aligns with an explicitly supplied Bahr."""
    if not target_bahr or not target_bahr.strip():
        return MetreAlignmentResult(
            target_bahr="",
            target_pattern="",
            candidate_weights=candidate_weights,
            compatible=False,
            alignment_distance=-1,
            status="unsupported",
            reason="no_explicit_bahr_supplied",
        )
    key = target_bahr.strip()
    pattern = KNOWN_BAHRS.get(key, key if set(key) <= VALID_WEIGHTS else "")
    if not pattern:
        return MetreAlignmentResult(
            target_bahr=key,
            target_pattern="",
            candidate_weights=candidate_weights,
            compatible=False,
            alignment_distance=-1,
            status="unsupported",
            reason="unknown_bahr_pattern",
        )
    clean_cand = candidate_weights.replace(" ", "")
    if not clean_cand or not (set(clean_cand) <= VALID_WEIGHTS):
        return MetreAlignmentResult(
            target_bahr=key,
            target_pattern=pattern,
            candidate_weights=candidate_weights,
            compatible=False,
            alignment_distance=-1,
            status="unresolved",
            reason="invalid_or_empty_candidate_weights",
        )
    dist = _dp_alignment_distance(clean_cand, pattern)
    return MetreAlignmentResult(
        target_bahr=key,
        target_pattern=pattern,
        candidate_weights=clean_cand,
        compatible=dist <= max_distance,
        alignment_distance=dist,
        status="compatible" if dist <= max_distance else "incompatible",
    )


def estimate_weights_with_izafat(base_weights: str, *, has_izafat: bool) -> str:
    """Simple helper illustrating that adding Izafat inserts one short syllable (`=`)."""
    return f"{base_weights}=" if has_izafat else base_weights

"""Offline unit tests for M9.6 source-addressed boundary selection and guardrails."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from app.engine.compact_selector import validate_compact_response
from app.schemas.ir import BoundaryType


def test_source_addressed_r_and_b_valid() -> None:
    r_vals, b_vals, warns = validate_compact_response(
        '{"r":{"2":1},"b":{"b0":"S","b1":"I","b2":"A"}}',
        expected_r_len=3,
        expected_b_len=3,
        cand_counts=[1, 0, 2],
    )
    assert r_vals == [0, -1, 1]
    assert b_vals == [BoundaryType.SPACE, BoundaryType.IZAFAT, BoundaryType.ATF]
    assert warns == []


def test_source_addressed_b_handles_missing_invalid_and_oob_without_guessing() -> None:
    r_vals, b_vals, warns = validate_compact_response(
        '{"r":{"0":0},"b":{"b0":"I","b99":"S","bad":"S","b1":"Z"}}',
        expected_r_len=2,
        expected_b_len=3,
        cand_counts=[1, 1],
    )
    assert r_vals == [0, 0]
    assert b_vals == [BoundaryType.IZAFAT, BoundaryType.UNRESOLVED, BoundaryType.UNRESOLVED]
    assert any("out_of_range_b_key:b99" in w for w in warns)
    assert any("invalid_b_key:bad" in w for w in warns)
    assert any("invalid_boundary_code:b1:Z" in w for w in warns)
    assert any("missing_b_keys:1/3" in w for w in warns)


def test_positional_b_remains_backwards_compatible() -> None:
    r_vals, b_vals, warns = validate_compact_response(
        '{"r":[0,-1],"b":["I"]}',
        expected_r_len=2,
        expected_b_len=1,
        cand_counts=[2, 0],
    )
    assert r_vals == [0, -1]
    assert b_vals == [BoundaryType.IZAFAT]
    assert warns == []


def test_reserved_page_script_refuses_without_authorization_flag() -> None:
    script = Path(__file__).resolve().parents[2] / "scripts" / "run_reserved_page_eval.py"
    proc = subprocess.run(
        [sys.executable, str(script), "--image", "never_opened.png", "--out-dir", "unused_dir"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 2
    assert "REFUSED" in proc.stderr

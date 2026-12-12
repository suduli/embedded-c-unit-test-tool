# implements: TOOL-UIX-090
"""The build tab's rules without Qt: the command, the report and the source a diagnostic points at."""

from __future__ import annotations

import json
from pathlib import Path

from ectt.bld.diagnostics import BuildDiagnostic
from ectt.gui.build import build_command, missing_fields, parse_report, source_excerpt


def test_the_command_is_build_run_with_only_the_filled_options() -> None:
    """verifies: TOOL-UIX-090 - the window builds with the same command a terminal would."""
    values = {"--root": "/p", "--unit": "src/a.c", "--harness": "h", "--output": "o", "--cflags": ""}
    assert build_command(values) == ["build-run", "--root", "/p", "--unit", "src/a.c", "--harness", "h", "--output", "o"]
    assert missing_fields({"--root": "/p"}) == ["--unit", "--harness", "--output"]


def test_a_report_gives_the_outcome_and_structured_diagnostics() -> None:
    """verifies: TOOL-UIX-090"""
    report = parse_report(
        json.dumps({
            "outcome": "build_failed", "diagnostics": ["a.c:1:2: error: x"],
            "structured_diagnostics": [{"file": "a.c", "line": 1, "column": 2, "severity": "error", "message": "x"}],
        })
    )
    assert report is not None and report.outcome == "build_failed"
    assert report.diagnostics == (BuildDiagnostic("a.c", 1, 2, "error", "x"),)
    assert parse_report("") is None and parse_report("not json") is None and parse_report('{"outcome": "x"}') is None


def test_the_source_of_a_diagnostic_is_read_relative_to_the_root(tmp_path: Path) -> None:
    """verifies: TOOL-UIX-090 - navigable to the offending location; a missing file is named, not raised."""
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "a.c").write_text("int x;\n", encoding="utf-8")
    found = BuildDiagnostic("src/a.c", 1, 1, "error", "m")
    assert source_excerpt(str(tmp_path), found) == ("int x;\n", "")
    assert source_excerpt("elsewhere", BuildDiagnostic(str(tmp_path / "src" / "a.c"), 1, 1, "error", "m"))[0] == "int x;\n"
    assert source_excerpt(str(tmp_path), BuildDiagnostic("nope.c", 1, 1, "error", "m")) == ("", "not_found")
    assert source_excerpt(str(tmp_path), BuildDiagnostic("", 0, 0, "error", "m")) == ("", "no_file")
    (tmp_path / "big.c").write_bytes(b"x" * (2 * 1024 * 1024 + 1))
    assert source_excerpt(str(tmp_path), BuildDiagnostic("big.c", 1, 1, "error", "m")) == ("", "too_large")

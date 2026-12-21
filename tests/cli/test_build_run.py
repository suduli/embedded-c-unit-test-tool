# implements: TOOL-EXE-010, TOOL-EXE-020, TOOL-EXE-030
"""``build-run`` end to end: analyze, generate-harness, host GCC, run (issue #432).

Nothing is faked: every step is the real command over a real C project, in a
directory whose name has a space.
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from ectt.cli.dispatch import run
from ectt.cli.exit_codes import EXIT_SUCCESS, EXIT_TEST_FAILURE, EXIT_TOOL_ERROR
from ectt.gui.build import parse_report, source_excerpt
from ectt.gui.commandline import kill_process_tree
from ectt.prj.project import Project

pytestmark = pytest.mark.skipif(shutil.which("gcc") is None, reason="needs gcc on PATH")

HEADER = """\
#ifndef CALC_H
#define CALC_H
extern int calc_total;
int calc_add(int a, int b);
int calc_scaled(int a);
int sensor_scale(void);
int offset_value(void);
#endif
"""

UNIT = """\
#include <stdio.h>
#include "calc.h"
int calc_total = 0;
int calc_add(int a, int b) { printf("adding"); calc_total += a + b; return a + b; }
int calc_scaled(int a) { return a * sensor_scale() + offset_value(); }
"""

OFFSET = "int offset_value(void) { return OFFSET; }\n"

PASSING = """\
void ectt_test_adds(void)
{
    if (calc_add(2, 3) != 5 || calc_total != 5) {
        ectt_fail("sum", "5", "other", "calc_test.c", 1u);
    }
}
void ectt_test_stubbed(void)
{
    if (calc_scaled(3) != 7) {
        ectt_fail("scaled", "7", "other", "calc_test.c", 2u);
    }
}
"""

FAILING = """\
void ectt_test_wrong_sum(void)
{
    int result = calc_add(2, 2);
    if (result != 5) {
        ectt_fail("sum", "5", ectt_number_token((unsigned long)result), "calc_test.c", 3u);
    }
}
void ectt_test_crashes(void)
{
    ectt_fail("before_crash", "1", "0", "calc_test.c", 4u);
    *(volatile int *)0 = 1;
}
"""

HANGING = "void ectt_test_hangs(void) { volatile int spin = 1; while (spin) {} }\n"

_END = "/* ectt:user-region: test-cases end */"


def _cli(*argv: str) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    code = run(list(argv), stdout=out, stderr=err)
    return code, out.getvalue(), err.getvalue()


@pytest.fixture()
def project(tmp_path: Path) -> Path:
    """An analysed project with a generated harness; returns the base directory."""
    root = tmp_path / "my project"
    (root / "src").mkdir(parents=True)
    (root / "src" / "calc.h").write_text(HEADER, encoding="utf-8")
    (root / "src" / "calc.c").write_text(UNIT, encoding="utf-8")
    (root / "src" / "offset.c").write_text(OFFSET, encoding="utf-8")
    compdb = [{"directory": str(root), "file": "src/calc.c", "arguments": ["gcc", "-c", "src/calc.c"]}]
    (tmp_path / "compile_commands.json").write_text(json.dumps(compdb), encoding="utf-8")
    code, _, err = _cli(
        "analyze", "--compdb", str(tmp_path / "compile_commands.json"), "--root", str(root),
        "--output", str(tmp_path / "ana"), "--system-headers-from", "gcc",
    )
    assert code == EXIT_SUCCESS, err
    code, _, err = _cli(
        "generate-harness", "--analysis", str(tmp_path / "ana" / "analysis.json"), "--unit", "src/calc.c",
        "--output", str(tmp_path / "gen"),
        "--stubs", json.dumps([{"name": "sensor_scale", "return_type": "int", "parameters": []}]),
    )
    assert code == EXIT_SUCCESS, err
    return tmp_path


def _write_tests(base: Path, tests: str) -> Path:
    harness = base / "gen" / "calc" / "harness.c"
    text = harness.read_text(encoding="utf-8")
    start = text.index("/* ectt:user-region: test-cases begin */")
    start = text.index("\n", start) + 1
    harness.write_text(text[:start] + tests + text[text.index(_END):], encoding="utf-8", newline="\n")
    return harness


def _build_run(base: Path, *extra: str) -> tuple[int, str, str]:
    return _cli(
        "build-run", "--root", str(base / "my project"), "--unit", "src/calc.c",
        "--harness", str(base / "gen" / "calc"), "--output", str(base / "build out"),
        "--sources", '["src/offset.c"]', "--cflags", '["-DOFFSET=7"]', *extra,
    )


def _outcomes(report: dict[str, Any]) -> dict[str, str]:
    return {r["test_id"]: r["outcome"] for r in report["result_set"]["results"]}


def test_passing_tests_exit_zero_and_write_the_result_set(project: Path) -> None:
    harness = _write_tests(project, PASSING)
    code, out, err = _build_run(project)
    assert code == EXIT_SUCCESS, err + out
    report = json.loads(out)
    assert report["outcome"] == "pass"
    digest = hashlib.sha256(harness.read_bytes()).hexdigest()
    stored = json.loads((project / "build out" / "results.json").read_text(encoding="utf-8"))
    assert stored == report["result_set"]
    assert stored["results"] == [
        {"outcome": "pass", "test_digest": digest, "test_id": "adds"},
        {"outcome": "pass", "test_digest": digest, "test_id": "stubbed"},
    ]
    assert stored["partial"] is False
    # The documented hand-over to the archive takes the file as written.
    Project.create(project / "my project", name="calc", source_roots=["src"])
    code, _, err = _cli(
        "archive-export", "--root", str(project / "my project"), "--out", str(project / "run.rec"),
        "--results", str(project / "build out" / "results.json"),
    )
    assert code == EXIT_SUCCESS, err


def test_failure_and_crash_are_reported_per_test(project: Path) -> None:
    _write_tests(project, PASSING + FAILING)
    code, out, err = _build_run(project)
    assert code == EXIT_TEST_FAILURE, err + out
    report = json.loads(out)
    assert report["outcome"] == "failed"
    assert _outcomes(report) == {"adds": "pass", "stubbed": "pass", "wrong_sum": "fail", "crashes": "error"}
    failed = next(r for r in report["result_set"]["results"] if r["test_id"] == "wrong_sum")
    assert failed["failures"] == [
        {"assertion": "sum", "expected": "5", "actual": "4", "location": {"file": "calc_test.c", "line": 3}}
    ]


def test_a_hanging_test_times_out(project: Path) -> None:
    _write_tests(project, HANGING)
    code, out, _ = _build_run(project, "--timeout", "2")
    assert code == EXIT_TEST_FAILURE
    assert _outcomes(json.loads(out)) == {"hangs": "timeout"}


def test_a_killed_run_keeps_the_results_of_finished_tests(project: Path) -> None:
    _write_tests(project, PASSING + HANGING)
    argv = [
        sys.executable, "-m", "ectt.cli", "build-run", "--root", str(project / "my project"),
        "--unit", "src/calc.c", "--harness", str(project / "gen" / "calc"),
        "--output", str(project / "build out"), "--sources", '["src/offset.c"]',
        "--cflags", '["-DOFFSET=7"]', "--progress",
    ]
    env = {**os.environ, "PYTHONPATH": os.pathsep.join(sys.path)}
    process = subprocess.Popen(argv, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, env=env)
    assert process.stderr is not None
    try:
        for line in process.stderr:
            if '"hangs"' in line:  # the third test has started
                break
    finally:
        kill_process_tree(process.pid)
        process.kill()
        process.communicate(timeout=30)
    journal = (project / "build out" / "results.partial.jsonl").read_text(encoding="utf-8")
    assert [json.loads(line)["results"][0]["test_id"] for line in journal.splitlines()] == ["adds", "stubbed"]
    assert not (project / "build out" / "results.json").exists()
    # A run that finishes leaves only the result set.
    _write_tests(project, PASSING)
    assert _build_run(project)[0] == EXIT_SUCCESS
    assert not (project / "build out" / "results.partial.jsonl").exists()


def test_a_build_failure_replaces_the_previous_results(project: Path) -> None:
    _write_tests(project, PASSING)
    assert _build_run(project)[0] == EXIT_SUCCESS
    # Compiles, but nothing defines the function: the link fails.
    _write_tests(project, "int nowhere(void);\nvoid ectt_test_a(void) { nowhere(); }\n")
    code, out, _ = _build_run(project)
    assert code == EXIT_TOOL_ERROR
    report = json.loads(out)
    assert report["outcome"] == "build_failed"
    assert any("nowhere" in line for line in report["diagnostics"])
    stored = json.loads((project / "build out" / "results.json").read_text(encoding="utf-8"))
    assert stored["results"] == [] and stored["not_executed"] == ["a"]


def test_a_compile_error_leaves_no_results_file(project: Path) -> None:
    _write_tests(project, PASSING)
    assert _build_run(project)[0] == EXIT_SUCCESS
    _write_tests(project, "#error broken\n")
    code, out, _ = _build_run(project)
    assert code == EXIT_TOOL_ERROR
    assert json.loads(out)["outcome"] == "build_failed"
    assert not (project / "build out" / "results.json").exists()


def test_a_harness_without_tests_is_refused(project: Path) -> None:
    code, out, err = _build_run(project)
    assert code == EXIT_TOOL_ERROR
    assert out == ""
    assert "reason=no_tests" in err


@pytest.mark.parametrize(
    ("option", "value", "reason"),
    [
        ("--sources", "src/offset.c", "invalid_json_list"),
        ("--cflags", '{"a": 1}', "invalid_json_list"),
        ("--sources", '["src/missing.c"]', "missing_input"),
        ("--harness", "no-such-directory", "missing_input"),
        ("--timeout", "0", "invalid_timeout"),
    ],
)
def test_bad_input_is_refused_by_name(project: Path, option: str, value: str, reason: str) -> None:
    _write_tests(project, PASSING)
    code, out, err = _build_run(project, option, value)
    assert code == EXIT_TOOL_ERROR
    assert out == ""
    assert f"reason={reason}" in err


def test_a_failed_build_reports_the_location_a_front_end_reads(project: Path) -> None:
    """verifies: TOOL-UIX-090 - checked without a window, against the compiler's real output."""
    _write_tests(project, "void ectt_test_a(void) { missing = 1; }\n")
    code, out, _ = _build_run(project)
    assert code == EXIT_TOOL_ERROR
    report = parse_report(out)
    assert report is not None and report.outcome == "build_failed"
    error = next(d for d in report.diagnostics if d.severity == "error")
    assert error.file.endswith("harness.c") and error.line > 0 and error.column > 0 and "missing" in error.message


def test_a_diagnostic_under_a_non_ascii_path_can_be_opened(tmp_path: Path) -> None:
    """verifies: TOOL-UIX-090 - the compiler's path survives decoding."""
    root = tmp_path / "caf\u00e9"
    (root / "h").mkdir(parents=True)
    (root / "a.c").write_text("int a(void) { return nope; }\n", encoding="utf-8")
    (root / "h" / "harness.c").write_text("void ectt_test_one(void) {}\n", encoding="utf-8")
    code, out, _ = _cli(
        "build-run", "--root", str(root), "--unit", "a.c", "--harness", str(root / "h"), "--output", str(tmp_path / "o")
    )
    assert code == EXIT_TOOL_ERROR
    report = parse_report(out)
    assert report is not None
    found = next(d for d in report.diagnostics if d.severity == "error")
    assert source_excerpt(str(root), found)[1] == "", found


@pytest.mark.parametrize("value", ["0", "-1", "inf", "nan", "1e12"])
def test_a_time_limit_outside_the_range_is_refused_before_building(project: Path, value: str) -> None:
    _write_tests(project, PASSING)
    code, out, err = _build_run(project, "--timeout", value)
    assert code == EXIT_TOOL_ERROR and out == "" and "--timeout" in err

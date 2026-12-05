"""End-to-end chain on the sample project, checked without Docker.

The gcov captures under tests/e2e/fixtures/ were produced by Docker gcc:14
(commands in fixtures/README.md). These tests run the analysis, measurement,
merge and report steps on them and compare against outputs committed under
tests/e2e/expected/. Steps that do not work are recorded as findings in
docs/glm-night/overnight-20261204/e2e-findings.md, not patched here.
"""

from __future__ import annotations

import io
import json
import os
from pathlib import Path

import pytest

from ectt.cli.coverage_run import run_coverage_commands
from ectt.cov.errors import CoverageError
from ectt.cov.gcov import read_gcov_document
from ectt.cov.merge import RunCoverage, merge_run_coverage

from . import run_chain

EXPECTED = run_chain.HERE / "expected"


@pytest.fixture(scope="module")
def summary() -> dict[str, dict[str, object]]:
    return json.loads((EXPECTED / "summary.json").read_text(encoding="utf-8"))


def test_chain_reproduces_the_committed_outputs(tmp_path: Path) -> None:
    assert run_chain.main(["--out", str(tmp_path)]) == 0
    for name in ("analysis.json", "summary.json", "merged.gcov.json"):
        assert (tmp_path / name).read_bytes() == (EXPECTED / name).read_bytes(), name


def test_each_run_measures_its_own_decisions(summary: dict[str, dict[str, object]]) -> None:
    assert summary["run_A"]["complete"] is True
    assert summary["run_B"]["complete"] is True
    assert summary["run_A"]["covered"] == 5
    assert summary["run_B"]["covered"] == 5
    functions = [d["function"] for d in summary["run_A"]["decisions"]]
    assert functions == ["classify", "scale"]


def test_merged_run_covers_at_least_what_each_run_covers(summary: dict[str, dict[str, object]]) -> None:
    assert summary["merged"]["covered"] == 7
    for index, name in enumerate(("classify", "scale")):
        merged_shown = summary["merged"]["decisions"][index]["conditions_shown"]
        for run in ("run_A", "run_B"):
            assert merged_shown >= summary[run]["decisions"][index]["conditions_shown"], (name, run)


def test_html_reports_name_the_unit_and_its_decisions() -> None:
    for name in ("runA_unit.html", "runB_unit.html", "merged_unit.html"):
        text = (EXPECTED / name).read_text(encoding="utf-8")
        assert "unit.c" in text, name
        assert "classify" in text and "scale" in text, name


def test_missing_source_is_refused(tmp_path: Path) -> None:
    out, err = io.StringIO(), io.StringIO()
    code = run_coverage_commands(
        ["coverage-run", "--config", "gcc", "--source", "no_such_unit.c",
         "--analysis", str(EXPECTED / "analysis.json"),
         "--gcov", str(run_chain.FIXTURES / "run_A" / "unit.gcov.json")],
        stdout=out, stderr=err,
    )
    assert code == 1
    assert "does not name an existing file" in err.getvalue()


def test_unknown_toolchain_configuration_is_refused() -> None:
    out, err = io.StringIO(), io.StringIO()
    previous = Path.cwd()
    os.chdir(run_chain.SAMPLE)
    try:
        code = run_coverage_commands(
            ["coverage-run", "--config", "no-such-compiler", "--source", "unit.c",
             "--analysis", str(EXPECTED / "analysis.json"),
             "--gcov", str(run_chain.FIXTURES / "run_A" / "unit.gcov.json")],
            stdout=out, stderr=err,
        )
    finally:
        os.chdir(previous)
    assert code == 1
    assert "unknown toolchain configuration" in err.getvalue()


def test_truncated_run_is_excluded_from_the_merge() -> None:
    run_a = read_gcov_document((run_chain.FIXTURES / "run_A" / "unit.gcov.json").read_text(encoding="utf-8"))
    run_b = read_gcov_document((run_chain.FIXTURES / "run_B" / "unit.gcov.json").read_text(encoding="utf-8"))
    result = merge_run_coverage([
        RunCoverage(test_id="run_A", outcome="pass", completeness="complete", document=run_a),
        RunCoverage(test_id="run_B", outcome="pass", completeness="truncated", document=run_b,
                    advisory="capture ended early"),
    ])
    assert [excluded.test_id for excluded in result.excluded] == ["run_B"]
    assert result.excluded[0].reason == "incomplete_artifact"


def test_unknown_run_outcome_is_refused() -> None:
    run_a = read_gcov_document((run_chain.FIXTURES / "run_A" / "unit.gcov.json").read_text(encoding="utf-8"))
    with pytest.raises(CoverageError):
        RunCoverage(test_id="run_A", outcome="maybe", completeness="complete", document=run_a)

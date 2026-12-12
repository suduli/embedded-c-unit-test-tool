# verifies: TOOL-UIX-210, TOOL-UIX-220
"""Progress lines and navigable failures around real builds and runs."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from ectt.cli.exit_codes import EXIT_TEST_FAILURE
from ectt.gui.results import RunProgress, result_rows
from ectt.gui.treemodel import load_tree, plan_runs
from tests.cli.test_project_tree import CALC, UNIT, _ectt, _project, _run_node, _shown

pytestmark = pytest.mark.skipif(shutil.which("gcc") is None, reason="needs gcc on PATH")

_END = "/* ectt:user-region: test-cases end */"

HAND = """\
void ectt_test_by_line(void) { ectt_fail("here_é", "1", "2", __FILE__, __LINE__); }
void ectt_test_by_name(void) { ectt_fail("there", "1", "2", "notes.c", 1u); }
void ectt_test_nowhere(void) { ectt_fail("lost", "1", "2", "no_such.c", 4u); }
"""


def _failures(tree: dict, test: str) -> list[dict]:
    found = []
    stack = [tree]
    while stack:
        node = stack.pop()
        stack.extend(node["children"])
        if node["kind"] == "case" and node["test_id"] == test:
            found = node["failures"]
    return found


@pytest.mark.parametrize("folder", ["my project", "prøj é"])
def test_failures_lead_to_their_source(tmp_path: Path, folder: str) -> None:
    root, analysis = _project(tmp_path, folder)
    _run_node(root, analysis, CALC)
    harness = next((root / "build" / "ectt" / "host" / "generated").rglob("harness.c"))
    harness.write_text(harness.read_text(encoding="utf-8").replace(_END, HAND + _END), encoding="utf-8", newline="\n")
    (harness.parent / "notes.c").write_text("/* notes */\n", encoding="utf-8")
    _run_node(root, analysis, CALC)

    tree = _shown(root, analysis)

    (generated,) = _failures(tree, "c.bad")
    tests_file = (root / generated["file"]).read_text(encoding="utf-8").splitlines()
    assert generated["file"] == "tests/calc.tests" and "c.bad" in tests_file[generated["line"] - 1]
    assert (generated["expected"], generated["actual"]) == ("6", "5")

    (by_line,) = _failures(tree, "by_line")
    assert by_line["assertion"] == "here_é"
    assert (root / by_line["file"]).resolve() == harness.resolve()
    assert "ectt_test_by_line" in harness.read_text(encoding="utf-8").splitlines()[by_line["line"] - 1]

    (by_name,) = _failures(tree, "by_name")
    assert (root / by_name["file"]).resolve() == (harness.parent / "notes.c").resolve()
    (nowhere,) = _failures(tree, "nowhere")
    assert (nowhere["file"], nowhere["line"], nowhere["reported"]) == ("", 0, "no_such.c:4")


def test_build_run_reports_each_test_and_keeps_one_report_on_stdout(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root, analysis = _project(tmp_path)
    _run_node(root, analysis, CALC)
    generated = next((root / "build" / "ectt" / "host" / "generated").rglob("harness.c")).parent
    capsys.readouterr()

    code, out, err = _ectt(
        "build-run", "--root", str(root), "--unit", UNIT, "--harness", str(generated), "--progress",
        "--test-cases", str(root / "tests" / "calc.tests"), "--output", str(root / "build" / "ectt" / "p"),
    )

    assert code == EXIT_TEST_FAILURE, (out, err)
    assert json.loads(out)["outcome"] == "failed"
    progress = RunProgress([0])
    lines = capsys.readouterr().err.splitlines()
    assert all(progress.feed(line) for line in lines), lines
    events = [json.loads(line)["ectt_progress"] for line in lines]
    assert [e["event"] for e in events] == ["build", "start", "done", "start", "done"]
    assert [e.get("outcome") for e in events if e["event"] == "done"] == ["fail", "pass"]
    assert progress.done == progress.total == 2


def test_a_test_that_crashes_opens_where_it_is_defined(tmp_path: Path) -> None:
    root, analysis = _project(tmp_path)
    _run_node(root, analysis, CALC)
    harness = next((root / "build" / "ectt" / "host" / "generated").rglob("harness.c"))
    crash = "void ectt_test_crash(void) { volatile int *p = 0; *p = 1; }\n"
    harness.write_text(harness.read_text(encoding="utf-8").replace(_END, crash + _END), encoding="utf-8", newline="\n")
    _run_node(root, analysis, CALC)
    tree, _error = load_tree(str(root), str(analysis))
    assert tree is not None

    (row,) = [r for r in result_rows(tree.node) if r.test == "crash"]

    cases = {r.test: r for r in result_rows(tree.node)}
    entry = (root / cases["c.good"].file).read_text(encoding="utf-8").splitlines()[cases["c.good"].line - 1]
    assert "c.good" in entry  # a case opens at its own entry, whatever its outcome
    assert row.outcome == "error" and (root / row.file).resolve() == harness.resolve()
    assert "ectt_test_crash" in harness.read_text(encoding="utf-8").splitlines()[row.line - 1]
    runs, why = plan_runs(tree, CALC)  # the harness is not mistaken for a test-case file
    assert not why and runs[0].test_files == ("tests/calc.tests",)

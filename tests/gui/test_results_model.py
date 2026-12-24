# verifies: TOOL-UIX-210, TOOL-UIX-220
"""Run selection, progress and result rows. No Qt, no compiler."""

from __future__ import annotations

import json
from pathlib import Path

from ectt.gui.results import RunOutcome, RunProgress, result_rows
from ectt.gui.treemodel import Tree, load_tree, plan_runs
from ectt.rep.tree import unit_key
from tests.rep.test_tree import (
    CALC,
    ENV,
    OTHER,
    UNIT,
    _case,
    _project,
    _record,
    _write_run,
)


def _tree(tmp_path: Path) -> Tree:
    cases = [_case("c.1", "add"), _case("c.2", "add"), _case("c.3", "sub"), _case("c.4", "read", unit=OTHER)]
    project = _project(tmp_path, cases[:3], sources=(UNIT, OTHER))
    from ectt.tcm.datacases import TestCasesFile, save_test_cases_file

    save_test_cases_file(TestCasesFile("1", (cases[3],)), tmp_path / "tests" / "io.tests")
    _write_run(project, unit_key(UNIT), [_record(cases[0], "pass"), _record(cases[1], "fail")])
    tree, error = load_tree(str(tmp_path))
    assert tree is not None, error
    return tree


def _planned(tree: Tree, nodes: list[str]) -> list[tuple[str, tuple[str, ...], int]]:
    runs, why = plan_runs(tree, nodes)
    assert not why, why
    return [(r.unit, r.select, r.expected) for r in runs]


def test_a_selection_runs_each_test_once(tmp_path: Path) -> None:
    tree = _tree(tmp_path)
    one, two = f"{CALC}/fn:add/case:c.1", f"{CALC}/fn:sub/case:c.3"
    io_unit = f"{ENV}/unit:{OTHER}"

    assert _planned(tree, [one]) == [(UNIT, ("c.1",), 1)]
    assert _planned(tree, [one, two]) == [(UNIT, ("c.1", "c.3"), 2)]
    # Overlapping and repeated nodes add nothing.
    assert _planned(tree, [one, one, f"{CALC}/fn:add"]) == [(UNIT, ("c.1", "c.2"), 2)]
    # A unit and one of its cases: the whole unit.
    assert _planned(tree, [one, CALC]) == [(UNIT, (), 3)]
    assert _planned(tree, [CALC, one]) == [(UNIT, (), 3)]
    # Nodes of different units run as one build per unit, in tree order.
    assert _planned(tree, [io_unit, two]) == [(UNIT, ("c.3",), 1), (OTHER, (), 1)]
    assert plan_runs(tree, []) == ([], "Select a node first.")


def test_progress_follows_the_engine_s_lines() -> None:
    progress = RunProgress([3, 2])
    assert (progress.done, progress.total) == (0, 5)

    def line(event: str, **facts: object) -> str:
        return json.dumps({"ectt_progress": {"event": event, **facts}}, sort_keys=True)

    assert progress.feed(line("build")) and progress.building
    assert progress.feed(line("start", index=1, total=4, test="t1"))
    assert (progress.done, progress.total, progress.current, progress.building) == (0, 6, "t1", False)
    assert progress.feed(line("done", index=1, total=4, test="t1", outcome="pass"))
    assert (progress.done, progress.current) == (1, "")
    progress.finish_unit()  # however it ended, nothing of it is still to come
    progress.start_unit(1)
    assert (progress.done, progress.total) == (4, 6)
    progress.finish_unit()
    assert progress.done == progress.total == 6


def test_other_error_output_is_not_taken_for_progress() -> None:
    progress = RunProgress([1])
    for text in ("ectt: error: nope", "", '{"ectt_progress": }', '{"ectt_progress": {"event": "start"}}', "{}"):
        assert not progress.feed(text), text
    assert progress.done == 0


def test_the_rows_are_the_tests_with_one_per_failure(tmp_path: Path) -> None:
    tree = _tree(tmp_path)

    rows = result_rows(tree.node)
    assert [(r.test, r.outcome) for r in rows] == [
        ("c.1", "pass"), ("c.2", "fail"), ("c.3", "not_run"), ("c.4", "not_run")]
    (failed,) = result_rows(tree.node, failures_only=True)
    assert (failed.assertion, failed.expected, failed.actual) == ("sum", "1", "2")
    assert failed.reported == "calc.c:3"


def _line(event: str, index: int = 1, total: int = 2, test: str = "t", **more: str) -> str:
    return json.dumps({"ectt_progress": {"event": event, "index": index, "total": total, "test": test, **more}})


def test_progress_counts_only_the_outcomes_the_engine_reported() -> None:
    progress = RunProgress([2, 3])
    progress.start_unit(0)
    assert progress.feed(_line("start")) and progress.finished is None
    assert progress.feed(_line("done", 1, outcome="pass")) and progress.finished == ("t", "pass")
    assert progress.feed(_line("done", 2, outcome="timeout"))
    progress.finish_unit()
    progress.start_unit(1)
    progress.finish_unit()  # its build failed: done for the bar, but nothing was reported
    assert progress.done == 5
    assert progress.counts["pass"] == 1 and progress.counts["timeout"] == 1 and sum(progress.counts.values()) == 2
    assert progress.unrun == [1]
    assert not progress.feed("cc: warning") and progress.finished is None


def test_a_run_is_clean_only_when_every_planned_test_passed() -> None:
    counts = {"pass": 3, "fail": 0, "error": 0, "timeout": 0, "not_run": 0}
    assert RunOutcome(counts, 3, 1.0).clean
    assert not RunOutcome(counts, 4, 1.0).clean and RunOutcome(counts, 4, 1.0).not_run == 1
    assert not RunOutcome(counts, 3, 1.0, cancelled=True).clean
    assert not RunOutcome(counts, 3, 1.0, unrun=("a.c",)).clean
    assert not RunOutcome(dict.fromkeys(counts, 0), 0, 1.0).clean  # nothing ran: not a success

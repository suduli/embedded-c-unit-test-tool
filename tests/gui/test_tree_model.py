# verifies: TOOL-UIX-110, TOOL-UIX-130
"""The Tree tab's model: loading through the engine, and what running a node means. No Qt."""

from __future__ import annotations

from pathlib import Path

import pytest

from ectt.gui.treemodel import Tree, load_tree, plan_runs, report_text
from ectt.prj.environments import Environment, create_environment
from tests.rep.test_tree import CALC, ENV, FRAMEWORK, OTHER, UNIT, _case, _project


def _loaded(tmp_path: Path, analysis: str = "") -> Tree:
    cases = [_case("c.1", "add"), _case("c.2", "add"), _case("c.3", "sub")]
    project = _project(tmp_path, cases, sources=(UNIT, OTHER))
    create_environment(project, Environment("cross", "gcc", "embedded", FRAMEWORK, sources=(UNIT,)))
    tree, error = load_tree(str(tmp_path), analysis)
    assert tree is not None, error
    return tree


def test_the_loaded_tree_matches_the_engine_s(tmp_path: Path) -> None:
    tree = _loaded(tmp_path)

    assert [env.name for env in tree.node.children] == ["cross", "host"]
    assert tree.node.counts["not_run"] == 6  # three cases in each environment
    assert tree.runnable == {"host"}
    assert tree.output == Path(tree.root) / "build" / "ectt"


def test_a_folder_that_is_not_a_project_is_refused_with_the_reason(tmp_path: Path) -> None:
    tree, error = load_tree(str(tmp_path))

    assert tree is None and error


def test_what_running_each_level_means(tmp_path: Path) -> None:
    tree = _loaded(tmp_path)

    def planned(node: str) -> list[tuple[str, str, tuple[str, ...]]]:
        runs, why = plan_runs(tree, node)
        assert why == ("Only host GCC environments can be run here, not: cross" if node == "project" else "")
        return [(r.environment, r.unit, r.select) for r in runs]

    host = [("host", UNIT, ()), ("host", OTHER, ())]
    assert planned("project") == host  # the embedded environment cannot be run here
    assert planned(ENV) == host
    assert planned(CALC) == [("host", UNIT, ())]
    assert planned(f"{CALC}/fn:add") == [("host", UNIT, ("c.1", "c.2"))]
    assert planned(f"{CALC}/fn:sub/case:c.3") == [("host", UNIT, ("c.3",))]


def test_what_cannot_be_run_says_why(tmp_path: Path) -> None:
    tree = _loaded(tmp_path)

    for node, word in (("env:cross", "cross"), ("env:nope", "Select")):
        runs, why = plan_runs(tree, node)
        assert not runs and word in why


def test_the_commands_for_a_unit(tmp_path: Path) -> None:
    tree = _loaded(tmp_path)
    (run_unit,), _why = plan_runs(tree, f"{CALC}/fn:sub")

    # Without an analysis file there is nothing to generate from.
    commands, why = run_unit.commands(tree)
    assert not commands and UNIT in why

    with_analysis = Tree(tree.root, "a.json", tree.node, (), tree.output, tree.runnable)
    commands, why = run_unit.commands(with_analysis, cflags='["-Iinc"]')
    assert not why and [c[0] for c in commands] == ["generate-harness", "build-run"]
    build = commands[1]
    assert build[build.index("--select") + 1] == '["c.3"]'
    assert "select-" in build[build.index("--output") + 1]
    assert build[build.index("--cflags") + 1] == '["-Iinc"]'
    assert build[build.index("--test-cases") + 1].endswith("calc.tests")


def test_the_report_is_the_engine_s_view_of_the_node(tmp_path: Path) -> None:
    tree = _loaded(tmp_path)

    text, error = report_text(tree, f"{CALC}/fn:add")

    assert not error and '"name": "add"' in text and "c.2" in text


def test_tree_formats_each_metric_and_missing_denominators() -> None:
    pytest.importorskip("PySide6")
    from ectt.gui.treepanel import _coverage
    from ectt.rep.tree import Node

    node = Node("unit", "unit", "x.c", covered=1, total=3,
                branch_covered=1, branch_total=2, function_covered=2, function_total=2)
    assert _coverage(node) == "33.3% (1/3)"
    assert _coverage(node, "branch") == "50.0% (1/2)"
    assert _coverage(node, "function") == "100.0% (2/2)"
    node.branch_total = 0
    assert "%" not in _coverage(node, "branch")


@pytest.mark.parametrize("coverage", ["none", "line", "branch", "mcdc"])
def test_environment_coverage_controls_host_collection(tmp_path: Path, coverage: str) -> None:
    from dataclasses import replace

    from ectt.prj.environments import read_environment, update_environment
    from ectt.prj.project import Project

    _loaded(tmp_path)
    project = Project.open(tmp_path)
    update_environment(project, replace(read_environment(project, "host"), coverage=coverage))
    tree, error = load_tree(str(tmp_path))
    assert tree is not None, error
    assert tree.coverage_enabled == (frozenset({"host"}) if coverage != "none" else frozenset())
    runs, why = plan_runs(tree, CALC)
    assert not why
    commands, why = runs[0].commands(replace(tree, analysis="analysis.json"))
    assert not why
    assert ("--coverage" in commands[-1]) == (coverage != "none")

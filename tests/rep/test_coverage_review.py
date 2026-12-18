# verifies: TOOL-COV-030
"""Tree and report regressions found by the review of the coverage producer (#483)."""

from __future__ import annotations

import json
import os

import pytest

from ectt.rep.tree import build_tree, unit_key
from tests.rep.test_tree import UNIT, _case, _gcov, _project, _record, _write_run


def _producer(project, folder, lines):
    """A document as build-run leaves it beside its run."""
    _gcov(project, lines, name="ectt-coverage")
    results = project.root / "build" / "ectt" / "host" / "results"
    (results / folder).mkdir(parents=True, exist_ok=True)
    os.replace(results / "ectt-coverage.gcov.json", results / folder / "ectt-coverage.gcov.json")


def test_coverage_of_a_replaced_selected_run_does_not_count(tmp_path):
    case = _case("c.1", "add")
    project = _project(tmp_path, [case])
    key = unit_key(UNIT)
    _write_run(project, f"{key}/select-aaaa", [_record(case, "pass")], selected=["c.1"], age=0)
    _producer(project, f"{key}/select-aaaa", [(1, "add", 1), (2, "add", 1)])
    _write_run(project, key, [_record(case, "pass")], age=5)
    _producer(project, key, [(1, "add", 1), (2, "add", 0)])
    tree, _problems = build_tree(project)
    assert (tree.covered, tree.total) == (1, 2)


@pytest.mark.parametrize("names", [("a", "z"), ("z", "a")])
def test_differently_instrumented_documents_never_lose_lines(tmp_path, names):
    project = _project(tmp_path, [_case("c.1", "add")])
    plain, branched = names
    _gcov(project, [(1, "add", 1), (99, "add", 1)], name=plain)
    _gcov(project, [(1, "add", 1), (2, "add", 1)], name=branched)
    path = project.root / "build" / "ectt" / "host" / "results" / f"{branched}.gcov.json"
    document = json.loads(path.read_text(encoding="utf-8"))
    document["files"][0]["lines"][0]["branches"] = [
        {"count": 1, "fallthrough": True, "throw": False},
        {"count": 0, "fallthrough": False, "throw": False},
    ]
    path.write_text(json.dumps(document), encoding="utf-8")
    tree, problems = build_tree(project)
    assert (tree.covered, tree.total) == (3, 3) and problems
    assert tree.to_dict()["coverage_metrics"]["branches"] is None

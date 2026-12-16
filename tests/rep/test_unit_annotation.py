# verifies: TOOL-UIX-250
"""The per-line coverage status of a unit (coverage-annotate), built on the tree's own loader.

No compiler: the gcov documents and results are written as the engine writes them.
"""

from __future__ import annotations

import io
import json
import os
from pathlib import Path

from ectt.cli.dispatch import run
from ectt.rep.tree import build_tree, environment_units, unit_annotation
from tests.rep.test_tree import UNIT, _case, _gcov, _nodes, _project

ENV = "host"


def _gcov_lines(project: Path, unit: str, lines: list[dict], name: str) -> Path:
    directory = project / "build" / "ectt" / "host" / "results"
    directory.mkdir(parents=True, exist_ok=True)
    document = {
        "format_version": "1",
        "gcc_version": "14.2.0",
        "current_working_directory": str(project),
        "data_file": "calc.gcda",
        "files": [{"file": unit, "functions": [], "lines": lines}],
    }
    path = directory / f"{name}.gcov.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    return path


def test_the_status_lines_agree_with_the_tree_counts(tmp_path: Path) -> None:
    """verifies: TOOL-UIX-250 - one loader: covered plus partial is the tree's covered, and the line count its total."""
    project = _project(tmp_path, [_case("c.1", "add")])
    _gcov(project, [(1, "add", 5), (2, "sub", 1), (3, "sub", 0), (4, "sub", 0)])

    root, _problems = build_tree(project)
    unit_node = _nodes(root)[f"env:{ENV}/unit:{UNIT}"]
    annotation = unit_annotation(project, ENV, UNIT)

    assert annotation.measured and annotation.reason == "" and not annotation.stale
    statuses = [line.status for line in annotation.lines]
    assert statuses == ["covered", "covered", "uncovered", "uncovered"]
    assert sum(status in ("covered", "partial") for status in statuses) == unit_node.covered
    assert len(annotation.lines) == unit_node.total


def test_a_line_one_run_left_partly_unexecuted_is_partial(tmp_path: Path) -> None:
    """verifies: TOOL-UIX-250 - the merge rule of cov/merge.py: counts add; a block is unexecuted if any run left it."""
    project = _project(tmp_path, [_case("c.1", "add")])
    _gcov_lines(project.root, UNIT, [{"line_number": 1, "function_name": "add", "count": 2,
                                      "unexecuted_block": True, "branches": []}], "first")
    _gcov_lines(project.root, UNIT, [{"line_number": 1, "function_name": "add", "count": 1,
                                      "unexecuted_block": False, "branches": []}], "second")

    annotation = unit_annotation(project, ENV, UNIT)

    assert [(line.line_number, line.count, line.status) for line in annotation.lines] == [(1, 3, "partial")]


def test_a_function_on_a_line_takes_the_later_documents_name_as_the_tree_always_did(tmp_path: Path) -> None:
    """verifies: TOOL-UIX-250 - the tree's function attribution is unchanged by the shared loader."""
    project = _project(tmp_path, [_case("c.1", "add")])
    _gcov_lines(project.root, UNIT, [{"line_number": 1, "function_name": "helper", "count": 1,
                                      "unexecuted_block": False, "branches": []}], "a-first")
    _gcov_lines(project.root, UNIT, [{"line_number": 1, "function_name": "helper_alt", "count": 0,
                                      "unexecuted_block": False, "branches": []}], "b-second")

    root, _problems = build_tree(project)
    nodes = _nodes(root)

    assert (nodes[f"env:{ENV}/unit:{UNIT}/fn:helper_alt"].covered,
            nodes[f"env:{ENV}/unit:{UNIT}/fn:helper_alt"].total) == (1, 1)
    assert f"env:{ENV}/unit:{UNIT}/fn:helper" not in nodes


def test_coverage_older_than_the_source_gives_no_lines_and_says_stale(tmp_path: Path) -> None:
    """verifies: TOOL-UIX-250 - old line numbers are never applied to changed source."""
    project = _project(tmp_path, [_case("c.1", "add")])
    _gcov(project, [(1, "add", 1)])
    source = project.root / UNIT
    later = source.stat().st_mtime_ns + 10_000_000_000
    os.utime(source, ns=(later, later))

    annotation = unit_annotation(project, ENV, UNIT)

    assert not annotation.measured and annotation.reason == "stale"
    assert annotation.lines == () and annotation.stale


def test_current_coverage_beside_stale_coverage_gives_the_current_lines_and_says_stale(tmp_path: Path) -> None:
    """verifies: TOOL-UIX-250 - the same as the tree: the current document counts, the old one is left out."""
    project = _project(tmp_path, [_case("c.1", "add")])
    old = _gcov_lines(project.root, UNIT, [{"line_number": 1, "function_name": "add", "count": 0,
                                            "unexecuted_block": False, "branches": []}], "old")
    source = project.root / UNIT
    now = old.stat().st_mtime_ns
    os.utime(old, ns=(now - 100_000_000_000, now - 100_000_000_000))
    os.utime(source, ns=(now - 50_000_000_000, now - 50_000_000_000))
    _gcov_lines(project.root, UNIT, [{"line_number": 1, "function_name": "add", "count": 4,
                                      "unexecuted_block": False, "branches": []}], "new")

    root, _problems = build_tree(project)
    annotation = unit_annotation(project, ENV, UNIT)

    assert annotation.measured and annotation.stale
    assert [(line.line_number, line.count, line.status) for line in annotation.lines] == [(1, 4, "covered")]
    assert _nodes(root)[f"env:{ENV}/unit:{UNIT}"].covered == 1


def test_a_missing_source_gives_no_lines_and_says_so(tmp_path: Path) -> None:
    """verifies: TOOL-UIX-250 - the same refusal the tree makes: the file is gone, so no status is measured."""
    project = _project(tmp_path, [_case("c.1", "add")])
    _gcov(project, [(1, "add", 1)])
    (project.root / UNIT).unlink()

    annotation = unit_annotation(project, ENV, UNIT)

    assert not annotation.measured and annotation.reason == "source_missing"
    assert annotation.lines == ()


def test_a_unit_without_coverage_says_no_coverage_data(tmp_path: Path) -> None:
    """verifies: TOOL-UIX-250 - no document is no status, not zero."""
    project = _project(tmp_path, [_case("c.1", "add")])

    annotation = unit_annotation(project, ENV, UNIT)

    assert not annotation.measured and annotation.reason == "no_coverage_data"
    assert annotation.lines == ()


def test_the_command_prints_the_fixed_fields_and_refuses_an_unknown_unit(tmp_path: Path) -> None:
    """verifies: TOOL-UIX-250 - justifications are reported as not recorded, and a wrong unit is refused."""
    project = _project(tmp_path, [_case("c.1", "add")])
    _gcov(project, [(1, "add", 1), (2, "add", 0)])

    out, err = io.StringIO(), io.StringIO()
    code = run(["coverage-annotate", "--root", str(project.root), "--environment", ENV, "--unit", UNIT],
               stdout=out, stderr=err)
    document = json.loads(out.getvalue())

    assert code == 0 and err.getvalue() == ""
    assert document["justifications"] == "not_recorded" and document["invalidated"] == []
    assert document["stale"] is False and document["reason"] == ""
    assert [line["status"] for line in document["lines"]] == ["covered", "uncovered"]
    assert all(line["justification_id"] is None for line in document["lines"])

    out, err = io.StringIO(), io.StringIO()
    code = run(["coverage-annotate", "--root", str(project.root), "--environment", ENV, "--unit", "src/nope.c"],
               stdout=out, stderr=err)
    assert code != 0 and "not a unit" in err.getvalue()
    assert environment_units(project, ENV) is not None
    assert environment_units(project, "missing") is None

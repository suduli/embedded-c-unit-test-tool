# verifies: TOOL-UIX-110, TOOL-UIX-120, TOOL-UIX-140
"""The project tree from files on disk: aggregation, staleness, coverage and filtering.

No compiler: results and gcov documents are written as the engine writes them.
"""

from __future__ import annotations

import hashlib
import io
import json
from pathlib import Path
from typing import Any

from ectt.cli.dispatch import run
from ectt.cli.exit_codes import EXIT_SUCCESS
from ectt.exh.results import (
    AssertionFailure,
    ExecutionMetadata,
    ResultSet,
    SourceLocation,
    dump_result_set,
    finalize_result,
)
from ectt.prj.environments import (
    ENVIRONMENT_FRAMEWORKS,
    Environment,
    create_environment,
)
from ectt.prj.project import Project
from ectt.rep.tree import Node, build_tree, filter_tree, unit_key
from ectt.tcm.datacases import (
    DataDrivenTestCase,
    TestCaseExpected,
    TestCaseInputs,
    TestCasesFile,
    refresh_digest,
    save_test_cases_file,
)

UNIT = "src/calc.c"
OTHER = "src/io.c"
FRAMEWORK = ENVIRONMENT_FRAMEWORKS[0]


def _case(case_id: str, function: str, unit: str = UNIT, a: str = "1") -> DataDrivenTestCase:
    return refresh_digest(
        DataDrivenTestCase(
            case_id=case_id,
            unit=unit,
            function=function,
            inputs=TestCaseInputs(parameters={"a": a}),
            expected=TestCaseExpected(return_value="1"),
            stubs=(),
        )
    )


def _project(tmp_path: Path, cases: list[DataDrivenTestCase], sources: tuple[str, ...] = (UNIT,)) -> Project:
    (tmp_path / "src").mkdir(parents=True)
    for source in sources:
        (tmp_path / source).write_text(f"/* {source} */\n", encoding="utf-8")
    project = Project.create(tmp_path, name="Demo")
    create_environment(project, Environment("host", "gcc", "host", FRAMEWORK, sources=sources))
    (tmp_path / "tests").mkdir()
    save_test_cases_file(TestCasesFile("1", tuple(cases)), tmp_path / "tests" / "calc.tests")
    return project


def _record(case: DataDrivenTestCase, outcome: str) -> Any:
    failures = ()
    if outcome == "fail":
        failures = (AssertionFailure("sum", "1", "2", SourceLocation("calc.c", 3)),)
    return finalize_result(case.case_id, outcome, case.content_digest, failures=failures)


def _write_run(
    project: Project, folder: str, records: list[Any], unit: str = UNIT, *, selected: bool = False
) -> Path:
    directory = project.root / "build" / "ectt" / "host" / "results" / folder
    directory.mkdir(parents=True, exist_ok=True)
    result_set = ResultSet("run-1", ExecutionMetadata("host", "gcc"), tuple(records))
    (directory / "results.json").write_text(dump_result_set(result_set), encoding="utf-8")
    digest = hashlib.sha256((project.root / unit).read_bytes()).hexdigest()
    (directory / "inputs.json").write_text(
        json.dumps({"unit": unit, "sources": {unit: digest}, "selected": selected}), encoding="utf-8"
    )
    return directory / "results.json"


def _gcov(project: Project, lines: list[tuple[int, str, int]], unit: str = UNIT, name: str = "a") -> None:
    directory = project.root / "build" / "ectt" / "host" / "results"
    directory.mkdir(parents=True, exist_ok=True)
    document = {
        "format_version": "1",
        "gcc_version": "14.2.0",
        "current_working_directory": str(project.root),
        "data_file": "calc.gcda",
        "files": [
            {
                "file": unit,
                "functions": [],
                "lines": [
                    {"line_number": number, "function_name": function, "count": count,
                     "unexecuted_block": False, "branches": []}
                    for number, function, count in lines
                ],
            }
        ],
    }
    (directory / f"{name}.gcov.json").write_text(json.dumps(document), encoding="utf-8")


def _nodes(root: Node) -> dict[str, Node]:
    return {node.id: node for node in root.walk()}


ENV = "env:host"
CALC = f"{ENV}/unit:{UNIT}"


def test_the_five_levels_and_the_counts_add_up(tmp_path: Path) -> None:
    cases = [_case("c.pass", "add"), _case("c.fail", "add"), _case("c.never", "sub")]
    project = _project(tmp_path, cases)
    _write_run(project, unit_key(UNIT), [_record(cases[0], "pass"), _record(cases[1], "fail")])

    root, problems = build_tree(project)

    nodes = _nodes(root)
    assert problems == []
    assert [nodes[i].kind for i in ("project", ENV, CALC, f"{CALC}/fn:add", f"{CALC}/fn:add/case:c.pass")] == [
        "project", "environment", "unit", "function", "case"]
    assert root.name == "Demo"
    assert root.counts == {"pass": 1, "fail": 1, "error": 0, "timeout": 0, "not_run": 1}
    assert nodes[f"{CALC}/fn:sub"].counts["not_run"] == 1
    assert "expected 1, got 2 (calc.c:3)" in nodes[f"{CALC}/fn:add/case:c.fail"].notes[0]
    assert not root.stale


def test_coverage_is_summed_lines_not_an_average_and_no_data_is_not_zero(tmp_path: Path) -> None:
    project = _project(tmp_path, [_case("c.1", "add")], sources=(UNIT, OTHER))
    # add: 1 of 1 line, sub: 1 of 3 -> the unit is 2 of 4 (50 %), not the 66 % average.
    _gcov(project, [(1, "add", 5), (2, "sub", 1), (3, "sub", 0), (4, "sub", 0)])

    root, problems = build_tree(project)

    nodes = _nodes(root)
    assert problems == []
    assert (nodes[f"{CALC}/fn:add"].covered, nodes[f"{CALC}/fn:add"].total) == (1, 1)
    assert (nodes[f"{CALC}/fn:sub"].covered, nodes[f"{CALC}/fn:sub"].total) == (1, 3)
    assert (root.covered, root.total) == (2, 4)
    other = nodes[f"{ENV}/unit:{OTHER}"]
    assert other.total == 0 and other.to_dict()["coverage"] is None


def test_two_coverage_documents_are_merged_by_line(tmp_path: Path) -> None:
    project = _project(tmp_path, [_case("c.1", "add")])
    _gcov(project, [(1, "add", 1), (2, "add", 0)], name="first")
    _gcov(project, [(1, "add", 0), (2, "add", 3)], name="second")

    root, _problems = build_tree(project)

    assert (root.covered, root.total) == (2, 2)


def test_an_edited_case_makes_its_result_stale_and_uncounted(tmp_path: Path) -> None:
    old = _case("c.1", "add", a="1")
    project = _project(tmp_path, [_case("c.1", "add", a="2")])
    _write_run(project, unit_key(UNIT), [_record(old, "pass")])

    root, _problems = build_tree(project)

    case = _nodes(root)[f"{CALC}/fn:add/case:c.1"]
    assert (case.outcome, case.stale, root.stale) == ("not_run", True, True)
    assert root.counts["pass"] == 0 and root.counts["not_run"] == 1
    assert "older version of the case" in case.notes[0]


def test_a_source_changed_since_the_run_makes_the_result_stale(tmp_path: Path) -> None:
    cases = [_case("c.1", "add")]
    project = _project(tmp_path, cases)
    _write_run(project, unit_key(UNIT), [_record(cases[0], "pass")])
    (tmp_path / UNIT).write_text("/* changed */\n", encoding="utf-8")

    root, _problems = build_tree(project)

    case = _nodes(root)[f"{CALC}/fn:add/case:c.1"]
    assert (case.outcome, case.stale) == ("not_run", True)
    assert UNIT in case.notes[0]


def test_a_case_whose_recorded_digest_is_wrong_is_stale(tmp_path: Path) -> None:
    project = _project(tmp_path, [_case("c.1", "add")])
    path = tmp_path / "tests" / "calc.tests"
    path.write_text(path.read_text(encoding="utf-8").replace('"a": "1"', '"a": "7"'), encoding="utf-8")

    root, _problems = build_tree(project)

    assert _nodes(root)[f"{CALC}/fn:add/case:c.1"].stale


def test_the_newest_run_of_a_test_wins(tmp_path: Path) -> None:
    cases = [_case("c.1", "add"), _case("c.2", "add")]
    project = _project(tmp_path, cases)
    full = _write_run(project, unit_key(UNIT), [_record(cases[0], "fail"), _record(cases[1], "pass")])
    one = _write_run(project, f"{unit_key(UNIT)}/select-1", [_record(cases[0], "pass")], selected=True)
    import os

    os.utime(full, ns=(1_000_000_000, 1_000_000_000))
    os.utime(one, ns=(2_000_000_000, 2_000_000_000))

    root, _problems = build_tree(project)

    assert root.counts["pass"] == 2 and root.counts["fail"] == 0


def test_hand_written_tests_of_the_latest_full_run_are_listed_under_their_unit(tmp_path: Path) -> None:
    project = _project(tmp_path, [_case("c.1", "add")])
    record = finalize_result("adds_by_hand", "pass", "harness-digest")
    _write_run(project, unit_key(UNIT), [record])

    root, _problems = build_tree(project)

    node = _nodes(root)[f"{CALC}/case:adds_by_hand"]
    assert node.outcome == "pass" and node.test_id == "adds_by_hand"


def test_unreadable_files_are_reported_and_do_not_stop_the_tree(tmp_path: Path) -> None:
    project = _project(tmp_path, [_case("c.1", "add")])
    results = project.root / "build" / "ectt" / "host" / "results" / "bad"
    results.mkdir(parents=True)
    (results / "results.json").write_text("{", encoding="utf-8")
    (results / "x.gcov.json").write_text("[]", encoding="utf-8")
    (tmp_path / "tests" / "broken.tests").write_text("nonsense: [", encoding="utf-8")

    root, problems = build_tree(project)

    assert len(problems) == 3
    assert root.counts["not_run"] == 1


def _measured(tmp_path: Path) -> Node:
    """add: 100 %, half: 50 % (1 of 2), none: 0 %, unmeasured: no data."""
    cases = [_case(f"c.{f}", f) for f in ("add", "half", "none", "unmeasured")]
    project = _project(tmp_path, cases)
    _gcov(project, [(1, "add", 1), (2, "half", 1), (3, "half", 0), (4, "none", 0)])
    _write_run(project, unit_key(UNIT), [_record(cases[0], "pass"), _record(cases[1], "fail")])
    root, _problems = build_tree(project)
    return root


def _functions(node: Node | None) -> set[str]:
    return set() if node is None else {n.name for n in node.walk() if n.kind == "function"}


def test_coverage_threshold_boundaries(tmp_path: Path) -> None:
    root = _measured(tmp_path)

    def below(limit: float) -> set[str]:
        return _functions(filter_tree(root, coverage_below=limit, match=""))

    # Strictly below: the threshold itself is met.
    assert below(50) == {"none"}
    assert below(50.01) == {"none", "half"}
    assert below(49.99) == {"none"}
    assert below(100) == {"none", "half"}
    # 0 keeps nothing, and a node without data is never "below".
    assert filter_tree(root, coverage_below=0) is None


def test_name_search_ignores_case_keeps_ancestors_and_the_match_s_children(tmp_path: Path) -> None:
    root = _measured(tmp_path)

    found = filter_tree(root, match="HALF")
    assert found is not None
    assert [n.name for n in found.walk()] == ["Demo", "host", UNIT, "half", "c.half"]
    whole_unit = filter_tree(root, match="CALC.C")
    assert whole_unit is not None and _functions(whole_unit) == {"add", "half", "none", "unmeasured"}
    assert filter_tree(root, match="nothing-like-this") is None


def test_status_filters(tmp_path: Path) -> None:
    root = _measured(tmp_path)

    assert _functions(filter_tree(root, status="fail")) == {"half"}
    assert _functions(filter_tree(root, status="pass")) == {"add"}
    assert _functions(filter_tree(root, status="not_run")) == {"none", "unmeasured"}
    assert filter_tree(root, status="stale") is None
    # filtering does not change the tree it was made from
    assert _functions(root) == {"add", "half", "none", "unmeasured"}


def _cli(*argv: str) -> tuple[int, Any, str]:
    out, err = io.StringIO(), io.StringIO()
    code = run(["project-tree", *argv], stdout=out, stderr=err)
    return code, json.loads(out.getvalue()) if out.getvalue() else None, err.getvalue()


def test_the_command_prints_the_tree_or_one_node_of_it(tmp_path: Path) -> None:
    _project(tmp_path, [_case("c.1", "add")])

    code, whole, _err = _cli("--root", str(tmp_path))
    assert code == EXIT_SUCCESS
    assert whole["tree"]["kind"] == "project" and whole["problems"] == []
    code, one, _err = _cli("--root", str(tmp_path), "--node", f"{CALC}/fn:add")
    assert code == EXIT_SUCCESS and one["tree"]["name"] == "add"
    code, none, _err = _cli("--root", str(tmp_path), "--match", "zzz")
    assert code == EXIT_SUCCESS and none["tree"] is None


def test_the_command_refuses_bad_filters(tmp_path: Path) -> None:
    _project(tmp_path, [_case("c.1", "add")])

    for argv in (["--status", "green"], ["--coverage-below", "101"], ["--coverage-below", "-1"],
                 ["--coverage-below", "nan"], ["--node", "env:none"]):
        code, data, err = _cli("--root", str(tmp_path), *argv)
        assert code != EXIT_SUCCESS and data is None and err, argv

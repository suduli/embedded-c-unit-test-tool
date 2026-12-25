# verifies: TOOL-UIX-110, TOOL-UIX-120, TOOL-UIX-140
"""The project tree from files on disk: aggregation, staleness, coverage and filtering.

No compiler: results and gcov documents are written as the engine writes them.
"""

from __future__ import annotations

import hashlib
import io
import json
import os
from pathlib import Path
from typing import Any

import pytest

from ectt.cli.dispatch import run
from ectt.cli.exit_codes import EXIT_SUCCESS
from ectt.exh.results import (
    AssertionFailure,
    ExecutionMetadata,
    ResultSet,
    SourceLocation,
    dump_result_set,
    finalize_result,
    result_set_to_dict,
)
from ectt.prj.environments import (
    ENVIRONMENT_FRAMEWORKS,
    Environment,
    create_environment,
)
from ectt.prj.project import Project
from ectt.rep import tree as tree_module
from ectt.rep.tree import Node, _case_lines, build_tree, filter_tree, unit_key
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


HARNESS = "build/ectt/host/generated/harness.c"


def _harness(project: Project, text: str = "/* harness */\n") -> str:
    """Write the harness the runs were built from; its digest is a hand-written test's."""
    path = project.root / HARNESS
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _write_run(
    project: Project,
    folder: str,
    records: list[Any],
    unit: str = UNIT,
    *,
    selected: list[str] | None = None,
    status: str = "done",
    hand_written: tuple[str, ...] = (),
    age: int = 0,
) -> Path:
    """One run folder as ``build-run`` leaves it; a later ``age`` is a newer run."""
    directory = project.root / "build" / "ectt" / "host" / "results" / folder
    directory.mkdir(parents=True, exist_ok=True)
    if status == "done":
        result_set = ResultSet("run-1", ExecutionMetadata("host", "gcc"), tuple(records))
        (directory / "results.json").write_text(dump_result_set(result_set), encoding="utf-8")
    digest = hashlib.sha256((project.root / unit).read_bytes()).hexdigest()
    inputs = directory / "inputs.json"
    inputs.write_text(
        json.dumps({
            "schema_version": "1", "unit": unit, "status": status, "selected": selected,
            "sources": {unit: digest}, "harness": HARNESS, "tests": list(hand_written),
            "cases": [r.test_id for r in records if r.test_id not in hand_written],
        }),
        encoding="utf-8",
    )
    stamp = (project.root / unit).stat().st_mtime_ns + (age + 1) * 1_000_000_000
    os.utime(inputs, ns=(stamp, stamp))
    return inputs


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


def test_a_newer_run_of_selected_tests_lies_over_the_full_run(tmp_path: Path) -> None:
    cases = [_case("c.1", "add"), _case("c.2", "add")]
    project = _project(tmp_path, cases)
    _write_run(project, "full", [_record(cases[0], "fail"), _record(cases[1], "pass")])
    _write_run(project, "full/select-1", [_record(cases[0], "pass")], selected=["c.1"], age=1)

    root, _problems = build_tree(project)

    assert root.counts["pass"] == 2 and root.counts["fail"] == 0
    # A full run after it is the new baseline: the older selection no longer counts.
    _write_run(project, "full", [_record(cases[0], "fail"), _record(cases[1], "pass")], age=2)
    root, _problems = build_tree(project)
    assert (root.counts["pass"], root.counts["fail"]) == (1, 1)


@pytest.mark.parametrize(("status", "words"), [("build_failed", "build failed"), ("incomplete", "did not finish")])
def test_a_full_run_that_did_not_finish_lets_no_older_result_through(
    tmp_path: Path, status: str, words: str
) -> None:
    cases = [_case("c.1", "add"), _case("c.2", "add")]
    project = _project(tmp_path, cases)
    harness = _harness(project)
    by_hand = finalize_result("by_hand", "pass", harness)
    _write_run(project, "full", [_record(cases[0], "pass"), by_hand], hand_written=("by_hand",))
    _write_run(project, "full/select-1", [_record(cases[1], "pass")], selected=["c.2"], age=1)
    _write_run(project, "full", [], status=status, hand_written=("by_hand",), age=2)

    root, _problems = build_tree(project)

    nodes = _nodes(root)
    assert root.counts["pass"] == 0 and root.counts["not_run"] == 3
    assert f"{CALC}/case:by_hand" in nodes  # still listed
    assert any(words in note for note in nodes[CALC].notes)


def test_an_unfinished_run_keeps_the_results_of_the_tests_that_had_finished(tmp_path: Path) -> None:
    cases = [_case("c.1", "add"), _case("c.2", "add"), _case("c.3", "add")]
    project = _project(tmp_path, cases)
    _write_run(project, "full", [_record(c, "pass") for c in cases])
    inputs = _write_run(project, "full", [], status="incomplete", age=1)
    lines = [
        json.dumps(result_set_to_dict(ResultSet("run-2", ExecutionMetadata("host", "gcc"), (record,))))
        for record in (_record(cases[0], "pass"), _record(cases[1], "fail"))
    ]
    # The last line was being written when the process was killed.
    journal = "".join(line + "\n" for line in lines) + lines[0][:20]
    inputs.with_name("results.partial.jsonl").write_text(journal, encoding="utf-8")

    root, problems = build_tree(project)

    nodes = _nodes(root)
    assert problems == []
    assert nodes[f"{CALC}/fn:add/case:c.1"].outcome == "pass"
    assert nodes[f"{CALC}/fn:add/case:c.2"].outcome == "fail"
    assert nodes[f"{CALC}/fn:add/case:c.2"].failures
    assert nodes[f"{CALC}/fn:add/case:c.3"].outcome == "not_run"  # the older pass stays hidden
    assert any("did not finish" in note for note in nodes[CALC].notes)


def test_a_selected_run_that_did_not_build_clears_only_what_it_selected(tmp_path: Path) -> None:
    cases = [_case("c.1", "add"), _case("c.2", "add")]
    project = _project(tmp_path, cases)
    _write_run(project, "full", [_record(cases[0], "pass"), _record(cases[1], "pass")])
    _write_run(project, "full/select-1", [], selected=["c.1"], status="build_failed", age=1)

    root, _problems = build_tree(project)

    assert (root.counts["pass"], root.counts["not_run"]) == (1, 1)


def test_hand_written_tests_are_listed_and_go_stale_with_their_harness(tmp_path: Path) -> None:
    project = _project(tmp_path, [_case("c.1", "add")])
    record = finalize_result("adds_by_hand", "pass", _harness(project))
    _write_run(project, "full", [record], hand_written=("adds_by_hand",))

    root, _problems = build_tree(project)
    node = _nodes(root)[f"{CALC}/case:adds_by_hand"]
    assert (node.outcome, node.stale) == ("pass", False)

    _harness(project, "/* the test body changed */\n")
    root, _problems = build_tree(project)
    node = _nodes(root)[f"{CALC}/case:adds_by_hand"]
    assert (node.outcome, node.stale) == ("not_run", True)


@pytest.mark.parametrize("how", ["removed", "unreadable"])
def test_a_case_that_is_gone_is_not_shown_as_a_hand_written_pass(tmp_path: Path, how: str) -> None:
    cases = [_case("c.1", "add"), _case("c.2", "add")]
    project = _project(tmp_path, cases)
    _write_run(project, "full", [_record(cases[0], "pass"), _record(cases[1], "pass")])
    path = tmp_path / "tests" / "calc.tests"
    if how == "removed":
        save_test_cases_file(TestCasesFile("1", (cases[0],)), path)
    else:
        path.write_text("nonsense: [", encoding="utf-8")

    root, _problems = build_tree(project)

    nodes = _nodes(root)
    assert f"{CALC}/case:c.2" not in nodes and root.stale
    assert root.counts["pass"] == (1 if how == "removed" else 0)
    assert any("no longer exist" in note and "c.2" in note for note in nodes[CALC].notes)


def test_results_without_a_record_of_their_inputs_are_not_counted(tmp_path: Path) -> None:
    cases = [_case("c.1", "add")]
    project = _project(tmp_path, cases)
    _write_run(project, "full", [_record(cases[0], "pass")]).unlink()

    root, problems = build_tree(project)

    assert root.counts["pass"] == 0 and any("ignored" in p for p in problems)


def test_an_unknown_inputs_version_is_reported_not_guessed(tmp_path: Path) -> None:
    cases = [_case("c.1", "add")]
    project = _project(tmp_path, cases)
    inputs = _write_run(project, "full", [_record(cases[0], "pass")])
    inputs.write_text(inputs.read_text(encoding="utf-8").replace('"schema_version": "1"', '"schema_version": "9"'),
                      encoding="utf-8")

    root, problems = build_tree(project)

    assert root.counts["pass"] == 0 and any("schema_version" in p for p in problems)


def test_coverage_older_than_the_source_is_left_out_and_marked(tmp_path: Path) -> None:
    project = _project(tmp_path, [_case("c.1", "add")])
    _gcov(project, [(1, "add", 1), (2, "add", 1)], name="old")
    source_time = (tmp_path / UNIT).stat().st_mtime_ns
    os.utime(tmp_path / "build" / "ectt" / "host" / "results" / "old.gcov.json",
             ns=(source_time - 1_000_000_000,) * 2)
    _gcov(project, [(10, "add", 0), (11, "add", 0)], name="new")
    os.utime(tmp_path / "build" / "ectt" / "host" / "results" / "new.gcov.json",
             ns=(source_time + 1_000_000_000,) * 2)

    root, _problems = build_tree(project)

    assert (root.covered, root.total) == (0, 2) and root.stale


def test_the_same_case_id_in_two_units_is_two_cases(tmp_path: Path) -> None:
    project = _project(tmp_path, [_case("c.1", "add")], sources=(UNIT, OTHER))
    save_test_cases_file(TestCasesFile("1", (_case("c.1", "read", unit=OTHER),)), tmp_path / "tests" / "io.tests")

    root, problems = build_tree(project)

    assert problems == [] and root.counts["not_run"] == 2


@pytest.mark.parametrize("condition", [{"status": "fail"}, {"coverage_below": 60.0}])
def test_a_name_match_still_applies_the_other_conditions_below_it(
    tmp_path: Path, condition: dict[str, Any]
) -> None:
    root = _measured(tmp_path)

    found = filter_tree(root, match="calc.c", **condition)

    assert _functions(found) == ({"half"} if "status" in condition else {"half", "none"})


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


@pytest.mark.parametrize("damage", ["gone", "corrupt"])
def test_a_newer_run_whose_results_are_lost_still_supersedes(tmp_path: Path, damage: str) -> None:
    cases = [_case("c.1", "add")]
    project = _project(tmp_path, cases)
    _write_run(project, "old", [_record(cases[0], "pass")])
    newer = _write_run(project, "new", [_record(cases[0], "pass")], age=1).with_name("results.json")
    if damage == "gone":
        newer.unlink()
    else:
        newer.write_text("{", encoding="utf-8")

    root, problems = build_tree(project)

    assert root.counts["pass"] == 0 and any(p.startswith("results new") for p in problems)


def _failed_at(case: DataDrivenTestCase, reported: str) -> Any:
    failure = AssertionFailure("sum", "1", "2", SourceLocation(reported, 1))
    return finalize_result(case.case_id, "fail", case.content_digest, failures=(failure,))


@pytest.mark.parametrize(
    ("reported", "expected"), [("src/util.h", "src/util.h"), ("lib/src/util.h", "lib/src/util.h")]
)
def test_an_exact_name_wins_over_the_same_ending_elsewhere(tmp_path: Path, reported: str, expected: str) -> None:
    case = _case("c.1", "add")
    project = _project(tmp_path, [case])
    for name in ("lib/src/util.h", "src/util.h"):
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text("/* u */\n", encoding="utf-8")
    inputs = _write_run(project, "full", [_failed_at(case, reported)])
    data = json.loads(inputs.read_text(encoding="utf-8"))
    for name in ("lib/src/util.h", "src/util.h"):
        data["sources"][name] = hashlib.sha256((tmp_path / name).read_bytes()).hexdigest()
    inputs.write_text(json.dumps(data), encoding="utf-8")

    root, _problems = build_tree(project)

    assert _nodes(root)[f"{CALC}/fn:add/case:c.1"].failures[0]["file"] == expected


def test_a_file_beside_the_harness_is_found_although_its_path_has_a_blank(tmp_path: Path) -> None:
    case = _case("c.1", "add")
    project = _project(tmp_path / "my project", [case])
    _harness(project)
    (project.root / HARNESS).with_name("check me.h").write_text("/* h */\n", encoding="utf-8")
    reported = str((project.root / HARNESS).with_name("check me.h")).replace(" ", "_")
    _write_run(project, "full", [_failed_at(case, reported)])

    root, _problems = build_tree(project)

    found = _nodes(root)[f"{CALC}/fn:add/case:c.1"].failures[0]["file"]
    assert found == HARNESS.replace("harness.c", "check me.h")


@pytest.mark.parametrize(
    "text",
    [
        '"test_cases":\n  - "id": "c.1"\n    "x": "y"\n',
        "test_cases:\n  - {unit: a, id: c.10, x: y}\n  - {unit: a, id: c.1, x: y}\n",
        "test_cases:\n  -   id:   c.1   # note\n",
    ],
)
def test_the_line_of_a_case_is_found_in_any_layout(tmp_path: Path, text: str) -> None:
    path = tmp_path / "a.tests"
    path.write_text(text, encoding="utf-8")

    line = _case_lines(path)["c.1"]

    assert "c.1" in text.splitlines()[line - 1] and "c.10" not in text.splitlines()[line - 1]


def test_many_failures_read_each_case_file_once(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    cases = [_case(f"c.{n}", "add") for n in range(50)]
    project = _project(tmp_path, cases)
    _write_run(project, "full", [_failed_at(case, "ectt-generated") for case in cases])
    reads: list[Path] = []
    monkeypatch.setattr(tree_module, "_case_lines", lambda path: reads.append(path) or {})

    build_tree(project)

    assert len(reads) == 1


def test_a_hand_written_test_is_found_at_its_definition(tmp_path: Path) -> None:
    harness = tmp_path / "harness.c"
    harness.write_text(
        "void ectt_test_a(void);\n"  # 1: prototype
        "/* old: void ectt_test_a(void) { }\n   void ectt_test_b(void) { } */\n"
        "// void ectt_test_b(void) {\n"
        '#if 0\n#ifdef X\n#endif\nvoid ectt_test_a(void) {}\n#else\nconst char *s = "void ectt_test_b(void) {";\n#endif\n'
        "void ectt_test_a(void)\n{\n}\n"  # 12
        "void ectt_test_b(void) {}\n",  # 15
        encoding="utf-8",
    )

    assert tree_module._definition_lines(harness) == {"a": 12, "b": 15}


_A = "void ectt_test_a(void) {}\n"


@pytest.mark.parametrize(
    ("source", "line"),
    [
        *((f"#if {off}\n{_A}#endif\n{_A}", 4) for off in ("(0)", "0U", "0L", "0x0", "!1", "!(1)")),
        ("#if(0)\n" + _A + "#endif\n" + _A, 4),
        (f"#if 1\n{_A}#else\n{_A}#endif\n", 2),
        (f"#if 0\n{_A}#elif 0\n{_A}#endif\n{_A}", 6),
        (f"#if 0\n{_A}#elif 1\n{_A}#else\n{_A}#endif\n", 4),
        (f"#if 0\n{_A}#elif X\n{_A}#endif\n", 4),
        (f"#ifdef NEVER\n{_A}#endif\n{_A}", 4),
        (f"#if defined(NEVER)\n#if 1\n{_A}#endif\n#endif\n{_A}", 6),
        (f"#ifndef GUARD\n{_A}#endif\n", 2),
        (f"#ifdef X\n{_A}#else\n{_A}#endif\n", 0),
        (f"#ifdef X\n#elif 1\n{_A}#else\n{_A}#endif\n", 3),
    ],
)
def test_a_disabled_copy_of_a_test_is_not_chosen(tmp_path: Path, source: str, line: int) -> None:
    harness = tmp_path / "harness.c"
    harness.write_text(source, encoding="utf-8")

    assert tree_module._definition_lines(harness).get("a", 0) == line


def test_branch_function_metrics_merge_and_aggregate_without_duplicate_denominators(tmp_path: Path) -> None:
    project = _project(tmp_path, [], sources=(UNIT, OTHER))
    directory = project.root / "build/ectt/host/results"
    directory.mkdir(parents=True)
    for name, counts in (("a", (1, 0)), ("b", (0, 1))):
        payload = {"format_version": "2", "gcc_version": "14.2", "data_file": name,
                   "files": [{"file": UNIT, "functions": [
                       {"name": "add", "start_line": 1, "end_line": 2, "execution_count": counts[0]},
                       {"name": "sub", "start_line": 3, "end_line": 4, "execution_count": counts[1]}],
                       "lines": [{"line_number": 1, "function_name": "add", "count": 1,
                                  "branches": [{"count": counts[0]}, {"count": counts[1]}]}]}]}
        (directory / f"{name}.gcov.json").write_text(json.dumps(payload))
    tree, problems = build_tree(project)
    assert not problems
    metrics = {"branches": {"covered": 2, "total": 2}, "functions": {"covered": 2, "total": 2}}
    for node in (tree, tree.children[0], _nodes(tree)[CALC]):
        assert node.to_dict()["coverage_metrics"] == metrics
    assert _nodes(tree)[f"{ENV}/unit:{OTHER}"].to_dict()["coverage_metrics"] == {"branches": None, "functions": None}
    from ectt.gui.treemodel import _node
    assert _node(tree.to_dict()).to_dict() == tree.to_dict()


def test_stale_metric_records_remain_unmeasured(tmp_path: Path) -> None:
    project = _project(tmp_path, [])
    _gcov(project, [(1, "add", 1)])
    directory = project.root / "build/ectt/host/results"
    path = next(directory.glob("*.gcov.json"))
    data = json.loads(path.read_text())
    data["files"][0]["functions"] = [{"name": "add", "start_line": 1, "end_line": 2, "execution_count": 1}]
    data["files"][0]["lines"][0]["branches"] = [{"count": 1}, {"count": 0}]
    path.write_text(json.dumps(data))
    changed = (project.root / UNIT).stat().st_mtime_ns
    os.utime(path, ns=(changed - 1_000_000_000,) * 2)
    tree, problems = build_tree(project)
    assert not problems
    assert tree.stale
    assert tree.to_dict()["coverage_metrics"] == {"branches": None, "functions": None}


def test_incompatible_instrumentation_is_reported_without_inventing_coverage(tmp_path: Path) -> None:
    project = _project(tmp_path, [])
    _gcov(project, [(1, "add", 0)], name="a")
    _gcov(project, [(1, "add", 1)], name="b")
    path = project.root / "build/ectt/host/results/b.gcov.json"
    data = json.loads(path.read_text())
    data["files"][0]["lines"][0]["branches"] = [{"count": 1}]
    path.write_text(json.dumps(data))
    tree, problems = build_tree(project)
    assert any("branch count" in problem for problem in problems)
    assert tree.covered == 1  # a line that ran is never lost; only the branch figures are dropped
    assert tree.to_dict()["coverage_metrics"]["branches"] is None


def test_failures_naming_the_same_file_search_for_it_once(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # Issue #477: a search per failure reads the disk thousands of times.
    cases = [_case(f"c.{i}", "add") for i in range(3)]
    project = _project(tmp_path, cases)
    _write_run(project, unit_key(UNIT), [_record(case, "fail") for case in cases])
    searched: list[str] = []
    find = tree_module._find_reported

    def counting(sources: Any, reported: str, run: Any) -> str:
        searched.append(reported)
        return find(sources, reported, run)

    monkeypatch.setattr(tree_module, "_find_reported", counting)

    root, _problems = build_tree(project)

    assert searched == ["calc.c"]
    assert [(f["file"], f["line"]) for node in root.walk() for f in node.failures] == [(UNIT, 3)] * 3

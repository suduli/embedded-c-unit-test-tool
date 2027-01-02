# verifies: TOOL-UIX-110, TOOL-UIX-120, TOOL-UIX-130
"""The tree around real runs: analyze, generate-harness, host GCC, then ``project-tree``."""

from __future__ import annotations

import io
import json
import os
import shutil
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from ectt.cli.dispatch import run
from ectt.cli.exit_codes import EXIT_SUCCESS, EXIT_TEST_FAILURE
from ectt.cli.output_roots import protected_roots
from ectt.gui.treemodel import can_build_anyway, load_tree, plan_runs
from ectt.prj.environments import Environment, create_environment
from ectt.prj.errors import ProjectError
from ectt.prj.project import Project
from ectt.rep.tree import unit_key
from ectt.tcm.datacases import (
    DataDrivenTestCase,
    StubSpec,
    TestCaseExpected,
    TestCaseInputs,
    TestCasesFile,
    refresh_digest,
    save_test_cases_file,
)

pytestmark = pytest.mark.skipif(shutil.which("gcc") is None, reason="needs gcc on PATH")

UNIT = "src/calc.c"
CALC = f"env:host/unit:{UNIT}"


def _case(case_id: str, expected: str) -> DataDrivenTestCase:
    return refresh_digest(
        DataDrivenTestCase(
            case_id=case_id,
            unit=UNIT,
            function="add",
            inputs=TestCaseInputs(parameters={"a": "2", "b": "3"}),
            expected=TestCaseExpected(return_value=expected),
            stubs=(),
        )
    )


def _ectt(*argv: str) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    return run(list(argv), stdout=out, stderr=err), out.getvalue(), err.getvalue()


def _project(tmp_path: Path, folder: str = "my project") -> tuple[Path, Path]:
    root = tmp_path / folder
    (root / "src").mkdir(parents=True)
    (root / "src" / "calc.h").write_text("int add(int a, int b);\n", encoding="utf-8")
    (root / UNIT).write_text('#include "calc.h"\nint add(int a, int b) { return a + b; }\n', encoding="utf-8")
    project = Project.create(root, name="Calc", source_roots=["src"])
    create_environment(project, Environment("host", "gcc", "host", "cmocka", sources=(UNIT,)))
    (root / "tests").mkdir()
    save_test_cases_file(
        TestCasesFile("1", (_case("c.good", "5"), _case("c.bad", "6"))), root / "tests" / "calc.tests"
    )
    compdb = tmp_path / "compile_commands.json"
    compdb.write_text(
        json.dumps([{"directory": str(root), "file": UNIT, "arguments": ["gcc", "-c", UNIT]}]), encoding="utf-8"
    )
    analysis = root / "build" / "ectt" / "cache"
    code, _out, err = _ectt("analyze", "--compdb", str(compdb), "--root", str(root), "--output", str(analysis))
    assert code == EXIT_SUCCESS, err
    return root, next(analysis.glob("*.json"))


def _run_node(root: Path, analysis: Path, node: str) -> list[int]:
    tree, error = load_tree(str(root), str(analysis))
    assert tree is not None, error
    runs, why = plan_runs(tree, node)
    assert not why
    codes = []
    for unit_run in runs:
        commands, refusal = unit_run.commands(tree)
        assert not refusal
        for argv in commands:
            code, out, err = _ectt(*argv)
            assert code in (EXIT_SUCCESS, EXIT_TEST_FAILURE), (argv, out, err)
            codes.append(code)
    return codes


def _shown(root: Path, analysis: Path) -> dict[str, Any]:
    code, out, err = _ectt("project-tree", "--root", str(root), "--analysis", str(analysis))
    assert code == EXIT_SUCCESS, err
    return json.loads(out)["tree"]


def test_running_nodes_fills_in_the_tree(tmp_path: Path) -> None:
    root, analysis = _project(tmp_path)

    before = _shown(root, analysis)
    assert before["counts"]["not_run"] == 2 and before["stale"] is False

    assert _run_node(root, analysis, CALC) == [EXIT_SUCCESS, EXIT_TEST_FAILURE]
    after = _shown(root, analysis)
    assert (after["counts"]["pass"], after["counts"]["fail"], after["counts"]["not_run"]) == (1, 1, 0)

    # A change to the source makes every result stale, and nothing counts as passed.
    (root / UNIT).write_text('#include "calc.h"\nint add(int a, int b) { return b + a; }\n', encoding="utf-8")
    changed = _shown(root, analysis)
    assert changed["stale"] is True and changed["counts"]["pass"] == 0

    # Running one case updates that case only.
    assert _run_node(root, analysis, f"{CALC}/fn:add/case:c.good")[-1] == EXIT_SUCCESS
    one = _shown(root, analysis)
    assert (one["counts"]["pass"], one["counts"]["not_run"]) == (1, 1)


def test_build_run_refuses_a_test_name_the_harness_lacks(tmp_path: Path) -> None:
    root, analysis = _project(tmp_path)
    _run_node(root, analysis, CALC)
    harness = next((root / "build" / "ectt" / "host" / "generated").rglob("harness.c")).parent

    code, _out, err = _ectt(
        "build-run", "--root", str(root), "--unit", UNIT, "--harness", str(harness),
        "--output", str(root / "build" / "ectt" / "other"), "--select", '["c.nope"]',
        "--test-cases", str(root / "tests" / "calc.tests"),
    )

    assert code not in (EXIT_SUCCESS, EXIT_TEST_FAILURE) and "c.nope" in err


def test_output_inside_a_source_root_is_still_refused(tmp_path: Path) -> None:
    root, analysis = _project(tmp_path)
    _run_node(root, analysis, CALC)
    harness = next((root / "build" / "ectt" / "host" / "generated").rglob("harness.c")).parent

    for output in (root / "src" / "out", root / "elsewhere"):
        code, _out, err = _ectt(
            "build-run", "--root", str(root), "--unit", UNIT, "--harness", str(harness),
            "--output", str(output), "--test-cases", str(root / "tests" / "calc.tests"),
        )
        assert code not in (EXIT_SUCCESS, EXIT_TEST_FAILURE) and err, output
        assert not output.exists()


def test_a_header_a_hand_written_test_and_a_failed_build_are_all_seen(tmp_path: Path) -> None:
    root, analysis = _project(tmp_path)
    _run_node(root, analysis, CALC)
    harness = next((root / "build" / "ectt" / "host" / "generated").rglob("harness.c"))
    end = "/* ectt:user-region: test-cases end */"
    harness.write_text(
        harness.read_text(encoding="utf-8").replace(end, "void ectt_test_by_hand(void) {}\n" + end),
        encoding="utf-8", newline="\n",
    )
    _run_node(root, analysis, f"{CALC}/fn:add/case:c.good")  # a selected run beside the full one
    _run_node(root, analysis, CALC)
    assert _shown(root, analysis)["counts"]["pass"] == 2

    # A header is part of what was built.
    header = root / "src" / "calc.h"
    header.write_text("int add(int a, int b);\n#define UNUSED 1\n", encoding="utf-8")
    changed = _shown(root, analysis)
    assert changed["stale"] is True and changed["counts"]["pass"] == 0

    # A build that fails leaves nothing passing, the older selected run included.
    header.write_text("int add(int a, int b);\n", encoding="utf-8")
    assert _shown(root, analysis)["counts"]["pass"] == 2
    harness.write_text(
        harness.read_text(encoding="utf-8").replace("by_hand(void) {}", "by_hand(void) { nonsense }"),
        encoding="utf-8", newline="\n",
    )
    tree, _error = load_tree(str(root), str(analysis))
    assert tree is not None
    commands, _refusal = plan_runs(tree, CALC)[0][0].commands(tree)
    for argv in commands:
        _ectt(*argv)
    failed = _shown(root, analysis)
    assert failed["counts"]["pass"] == 0 and failed["counts"]["fail"] == 0
    assert "the last build failed" in failed["children"][0]["children"][0]["notes"]


def test_a_unit_with_stubs_runs_again_after_a_case_is_edited(tmp_path: Path) -> None:
    root, _analysis = _project(tmp_path)
    (root / "src" / "calc.h").write_text("int add(int a, int b);\nint offset(void);\n", encoding="utf-8")
    (root / UNIT).write_text(
        '#include "calc.h"\nint add(int a, int b) { return a + b + offset(); }\n', encoding="utf-8"
    )
    cache = root / "build" / "ectt" / "cache2"
    code, _out, err = _ectt("analyze", "--compdb", str(tmp_path / "compile_commands.json"),
                            "--root", str(root), "--output", str(cache))
    assert code == EXIT_SUCCESS, err
    analysis = next(cache.glob("*.json"))
    tests = root / "tests" / "calc.tests"

    def write_case(expected: str) -> None:
        case = refresh_digest(replace(_case("c.good", expected), stubs=(StubSpec("offset", "fixed", ("1",)),)))
        save_test_cases_file(TestCasesFile("1", (case,)), tests)

    write_case("6")
    tree, _error = load_tree(str(root), str(analysis))
    assert tree is not None
    run_unit = plan_runs(tree, CALC)[0][0]
    commands, why = run_unit.commands(tree)
    assert not commands and "--stubs" in why  # nothing recorded yet: say what to do

    generated = tree.output / "host" / "generated" / unit_key(UNIT)
    code, _out, err = _ectt(
        "generate-harness", "--analysis", str(analysis), "--unit", UNIT, "--output", str(generated),
        "--test-cases", str(tests), "--stubs", '[{"name": "offset", "return_type": "int", "parameters": []}]',
    )
    assert code == EXIT_SUCCESS, err
    assert _run_node(root, analysis, CALC)[-1] == EXIT_SUCCESS
    write_case("7")  # now wrong: the window regenerates with the recorded stubs and runs it
    assert _run_node(root, analysis, CALC)[-1] == EXIT_TEST_FAILURE


def test_a_test_file_shared_by_two_units_is_refused_before_anything_runs(tmp_path: Path) -> None:
    root, analysis = _project(tmp_path)
    other = refresh_digest(replace(_case("c.other", "5"), unit="src/io.c"))
    save_test_cases_file(TestCasesFile("1", (_case("c.good", "5"), other)), root / "tests" / "calc.tests")
    tree, _error = load_tree(str(root), str(analysis))
    assert tree is not None

    commands, why = plan_runs(tree, CALC)[0][0].commands(tree)

    assert not commands and "other units" in why


@pytest.mark.parametrize("output_root", [".", "tests", "environments/out"])
def test_an_output_root_among_authored_state_relaxes_nothing(tmp_path: Path, output_root: str) -> None:
    (tmp_path / "environments").mkdir()
    try:
        project = Project.create(tmp_path, name="x", output_root=output_root)
    except ProjectError:
        return  # refused at creation, which is as good
    target = project.root / output_root / "new"

    assert protected_roots(target, project.root, []) == [project.root]


def test_a_harness_and_sources_outside_the_project_are_not_stale(tmp_path: Path) -> None:
    root, analysis = _project(tmp_path)
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "lib.c").write_text("int unused_lib(void) { return 1; }\n", encoding="utf-8")
    tests = str(root / "tests" / "calc.tests")
    code, _out, err = _ectt("generate-harness", "--analysis", str(analysis), "--unit", UNIT,
                            "--output", str(outside / "gen"), "--test-cases", tests)
    assert code == EXIT_SUCCESS, err
    code, out, err = _ectt(
        "build-run", "--root", str(root), "--unit", UNIT, "--harness", str(outside / "gen" / "calc"),
        "--sources", json.dumps(["../outside/lib.c"]), "--test-cases", tests,
        "--output", str(root / "build" / "ectt" / "host" / "results" / "cli"),
    )
    assert code == EXIT_TEST_FAILURE, (out, err)

    shown = _shown(root, analysis)

    assert shown["stale"] is False and (shown["counts"]["pass"], shown["counts"]["fail"]) == (1, 1)
    (outside / "lib.c").write_text("int unused_lib(void) { return 2; }\n", encoding="utf-8")
    assert _shown(root, analysis)["stale"] is True


def _build_with(
    root: Path, analysis: Path, *flags: str, more: tuple[str, ...] = (), folder: str = "cli", code_expected: int = EXIT_TEST_FAILURE
) -> None:
    """The unit's cases built and run with extra compiler flags: one passes, one fails."""
    tests = str(root / "tests" / "calc.tests")
    generated = root / "build" / "ectt" / "host" / "generated"
    code, _out, err = _ectt("generate-harness", "--analysis", str(analysis), "--unit", UNIT,
                            "--output", str(generated), "--test-cases", tests)
    assert code == EXIT_SUCCESS, err
    code, out, err = _ectt(
        "build-run", "--root", str(root), "--unit", UNIT, "--harness", str(generated / "calc"), "--test-cases", tests,
        "--output", str(root / "build" / "ectt" / "host" / "results" / folder), "--cflags", json.dumps(flags), *more,
    )
    assert code == code_expected, (out, err)


@pytest.mark.parametrize(
    ("flag", "edited"),
    [
        ("@flags.rsp", "flags.rsp"),
        ("@outer.rsp", "flags.rsp"),
        ("@../opts.rsp", "../opts.rsp"),
        ("-specs=my.specs", "my.specs"),
    ],
    ids=["response-file", "nested", "outside-the-project", "specs-file"],
)
def test_a_result_is_stale_once_a_file_the_flags_are_read_from_changes(
    tmp_path: Path, flag: str, edited: str
) -> None:
    """verifies: TOOL-UIX-120 - the flags read the same, what the compiler reads from them does not."""
    root, analysis = _project(tmp_path)
    for name, content in {
        "flags.rsp": b"-DUNUSED=1\r\n",  # other line endings are not a change
        "outer.rsp": b"@flags.rsp\r\n",
        "../opts.rsp": b"-DUNUSED=1\r\n",
        "my.specs": b"*cpp:\n+ -DUNUSED=1\n\n",
    }.items():
        (root / name).write_bytes(content)
    _build_with(root, analysis, flag)
    current = _shown(root, analysis)
    assert current["stale"] is False and current["counts"]["pass"] == 1

    (root / edited).write_bytes((root / edited).read_bytes().replace(b"=1", b"=2"))

    changed = _shown(root, analysis)
    assert changed["stale"] is True and changed["counts"]["pass"] == 0

    (root / edited).unlink()
    assert _shown(root, analysis)["stale"] is True


def test_a_specs_file_only_the_compiler_finds_does_not_make_results_stale(tmp_path: Path) -> None:
    """verifies: TOOL-UIX-120 - a file that cannot be read here is not one that changed."""
    root, analysis = _project(tmp_path)
    (root / "specs").mkdir()
    (root / "specs" / "mine.specs").write_bytes(b"*cpp:\n+ -DUNUSED=1\n\n")

    _build_with(root, analysis, "-Bspecs/", "-specs=mine.specs")

    shown = _shown(root, analysis)
    assert shown["stale"] is False and shown["counts"]["pass"] == 1


def test_the_null_device_as_a_specs_file_does_not_leave_results_stale_for_ever(tmp_path: Path) -> None:
    """verifies: TOOL-UIX-120 - it reads, but it is no file that could be compared later."""
    root, analysis = _project(tmp_path)

    _build_with(root, analysis, f"-specs={os.devnull}")

    shown = _shown(root, analysis)
    assert shown["stale"] is False and shown["counts"]["pass"] == 1


@pytest.mark.skipif(shutil.which("gcov") is None, reason="needs gcov on PATH")
def test_coverage_follows_what_its_own_run_took_arguments_from(tmp_path: Path) -> None:
    """verifies: TOOL-UIX-120 - by content, not by time; another run's argument file is not its own."""
    root, analysis = _project(tmp_path)

    def unit() -> tuple[bool, object]:
        node = _shown(root, analysis)["children"][0]["children"][0]
        return node["stale"], node["coverage"]

    (root / "a.rsp").write_bytes(b"-DUNUSED=1\n")
    _build_with(root, analysis, "@a.rsp", more=("--coverage",))
    full = unit()
    assert full[0] is False and full[1] is not None
    record = root / "build" / "ectt" / "host" / "results" / "cli" / "inputs.json"
    assert json.loads(record.read_text(encoding="utf-8"))["argument_files"] == ["a.rsp"]

    (root / "a.rsp").write_bytes(b"-DUNUSED=1\n")  # written again, as a build script does
    assert unit() == full
    (root / "a.rsp").write_bytes(b"-DUNUSED=3\n")
    assert unit() == (True, None)
    os.utime(root / "a.rsp", ns=(10**18, 10**18))  # restored with an older time
    assert unit() == (True, None)
    (root / "a.rsp").write_bytes(b"-DUNUSED=1\n")
    assert unit() == full

    (root / "b.rsp").write_bytes(b"-DUNUSED=2\n")
    _build_with(root, analysis, "@b.rsp", more=("--coverage", "--select", '["c.good"]'), folder="one",
                code_expected=EXIT_SUCCESS)

    assert unit() == full


@pytest.mark.skipif(shutil.which("gcov") is None, reason="needs gcov on PATH")
@pytest.mark.parametrize("measuring", [("--coverage",), ()], ids=["it-measures", "it-does-not"])
def test_coverage_from_before_a_header_that_only_a_later_run_read_is_not_counted(
    tmp_path: Path, measuring: tuple[str, ...]
) -> None:
    """verifies: TOOL-UIX-120 - the new header hides the old one, so the older figures are of other code."""
    root, analysis = _project(tmp_path)
    (root / "inc").mkdir()
    (root / "inc" / "cfg.h").write_bytes(b"#define UNUSED 1\n")
    (root / "src" / "calc.h").write_bytes(b'#include "cfg.h"\nint add(int a, int b);\n')
    _build_with(root, analysis, "-Iinc", more=("--coverage",))

    (root / "src" / "cfg.h").write_bytes(b"#define UNUSED 2\n")  # found before inc/ from now on
    # A coarse file clock can give the two the same time: put the header just after the first coverage.
    measured = (root / "build" / "ectt" / "host" / "results" / "cli" / "ectt-coverage.gcov.json").stat().st_mtime_ns
    os.utime(root / "src" / "cfg.h", ns=(measured + 1_000_000,) * 2)
    _build_with(root, analysis, "-Iinc", more=("--select", '["c.good"]', *measuring), folder="one",
                code_expected=EXIT_SUCCESS)

    node = _shown(root, analysis)["children"][0]["children"][0]
    assert "coverage measured before the source changed is left out" in node["notes"], node["notes"]
    assert (node["coverage"] is None) == (not measuring)


def test_a_refused_run_does_not_bring_old_coverage_back(tmp_path: Path) -> None:
    root, analysis = _project(tmp_path)
    _run_node(root, analysis, CALC)
    results = next((root / "build" / "ectt" / "host" / "results").iterdir())
    gcov = {
        "format_version": "1", "gcc_version": "14.2.0", "current_working_directory": str(root),
        "data_file": "calc.gcda",
        "files": [{"file": UNIT, "functions": [], "lines": [
            {"line_number": 2, "function_name": "add", "count": 1, "unexecuted_block": False, "branches": []}]}],
    }
    (results / "calc.gcov.json").write_text(json.dumps(gcov), encoding="utf-8")
    assert _shown(root, analysis)["coverage"] == {"covered": 1, "total": 1}

    header = root / "src" / "calc.h"
    header.write_text("int add(int a, int b);\n#define UNUSED 1\n", encoding="utf-8")
    later = (results / "calc.gcov.json").stat().st_mtime_ns + 1_000_000_000
    os.utime(header, ns=(later, later))
    harness = next((root / "build" / "ectt" / "host" / "generated").rglob("harness.c")).parent
    code, _out, _err = _ectt(  # refused: the harness holds cases and no --test-cases is given
        "build-run", "--root", str(root), "--unit", UNIT, "--harness", str(harness), "--output", str(results))
    assert code not in (EXIT_SUCCESS, EXIT_TEST_FAILURE)

    shown = _shown(root, analysis)
    assert shown["coverage"] is None and shown["stale"] is True


def test_the_window_regenerates_a_harness_that_exposes_statics_as_one(tmp_path: Path) -> None:
    root, analysis = _project(tmp_path)
    tree, _error = load_tree(str(root), str(analysis))
    assert tree is not None
    run_unit = plan_runs(tree, CALC)[0][0]
    generated = tree.output / "host" / "generated" / unit_key(UNIT)
    code, _out, err = _ectt(
        "generate-harness", "--analysis", str(analysis), "--unit", UNIT, "--output", str(generated),
        "--test-cases", str(root / "tests" / "calc.tests"), "--expose-statics",
    )
    assert code == EXIT_SUCCESS, err

    commands, why = run_unit.commands(tree)

    assert not why and "--expose-statics" in commands[0]
    assert _run_node(root, analysis, CALC)[0] == EXIT_SUCCESS
    assert can_build_anyway(commands[1])
    assert not can_build_anyway(["build-run", "--harness", str(tmp_path / "none")])

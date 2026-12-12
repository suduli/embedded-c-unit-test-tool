# verifies: TOOL-UIX-110, TOOL-UIX-120, TOOL-UIX-130
"""The tree around real runs: analyze, generate-harness, host GCC, then ``project-tree``."""

from __future__ import annotations

import io
import json
import shutil
from pathlib import Path
from typing import Any

import pytest

from ectt.cli.dispatch import run
from ectt.cli.exit_codes import EXIT_SUCCESS, EXIT_TEST_FAILURE
from ectt.gui.treemodel import load_tree, plan_runs
from ectt.prj.environments import Environment, create_environment
from ectt.prj.project import Project
from ectt.tcm.datacases import (
    DataDrivenTestCase,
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


def _project(tmp_path: Path) -> tuple[Path, Path]:
    root = tmp_path / "my project"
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

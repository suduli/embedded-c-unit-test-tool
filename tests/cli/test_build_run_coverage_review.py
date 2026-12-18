# verifies: TOOL-COV-030
"""Regressions found by the review of the host coverage producer (#483)."""

from __future__ import annotations

import io
import json
import os
import shutil
import subprocess

import pytest

from ectt.cli.dispatch import run
from ectt.cov import read_gcov_document
from ectt.prj.environments import Environment, create_environment
from ectt.prj.project import Project
from ectt.rep.tree import build_tree
from tests.cli.test_build_run import PASSING, _build_run, _write_tests
from tests.cli.test_build_run import project as project_fixture

project = project_fixture
pytestmark = pytest.mark.skipif(shutil.which("gcc") is None, reason="needs gcc on PATH")

CRASHING = PASSING + "\nvoid ectt_test_crash(void) { volatile int *p = 0; *p = 1; }\n"


def test_a_non_ascii_project_is_measured_and_leaves_no_stray_folder(project):
    moved = project.parent / f"{project.name}-nonascii-\u00e9"
    shutil.copytree(project, moved)
    _write_tests(moved, PASSING)
    root = moved / "my project"
    model = Project.create(root, name="Demo", source_roots=["src"])
    create_environment(model, Environment("host", "gcc", "host", "cmocka", sources=("src/calc.c",)))
    code, out, err = _build_run(moved, "--coverage", "--output", str(root / "build" / "ectt" / "host" / "results" / "u"))
    assert code == 0, err + out
    assert json.loads(out)["coverage"]["status"] == "measured"
    assert not list(moved.parent.glob("*nonascii-\u00c3*"))
    tree, problems = build_tree(model)
    assert tree.total > 0 and tree.covered > 0, problems


def test_a_crashed_test_keeps_exit_code_10_and_publishes_nothing(project):
    _write_tests(project, CRASHING)
    code, out, err = _build_run(project, "--coverage")
    report = json.loads(out)
    assert code == 10, err + out
    assert report["coverage"]["status"] == "not_published"
    assert not (project / "build out" / "ectt-coverage.gcov.json").exists()


def test_same_basename_sources_each_keep_their_coverage(project):
    _write_tests(project, PASSING)
    other = project / "my project" / "other"
    other.mkdir()
    (other / "calc.c").write_text("int other_calc(int x) { return x + 1; }\n", encoding="utf-8")
    code, out, err = _build_run(project, "--coverage", "--sources", '["src/offset.c", "other/calc.c"]')
    assert code == 0, err + out
    document = read_gcov_document((project / "build out" / "ectt-coverage.gcov.json").read_bytes())
    names = {f.file.replace("\\", "/") for f in document.files if f.lines}
    assert any(n.endswith("other/calc.c") for n in names), names
    assert any(n.endswith("calc.c") and not n.endswith("other/calc.c") for n in names), names


def test_two_functions_on_one_line_are_measured(project):
    unit = project / "my project" / "src" / "calc.c"
    unit.write_text(unit.read_text(encoding="utf-8") + "int a1(int x){return x>0?1:2;} int b1(int x){return x+1;}\n",
                    encoding="utf-8")
    _write_tests(project, PASSING)
    code, out, err = _build_run(project, "--coverage")
    assert code == 0, err + out
    assert json.loads(out)["coverage"]["status"] == "measured"


def test_the_html_report_names_the_unit_as_given_and_says_when_there_is_nothing_to_cover(project):
    _write_tests(project, PASSING)
    assert _build_run(project, "--coverage")[0] == 0
    root = project / "my project"
    gcov = project / "build out" / "ectt-coverage.gcov.json"
    html = project / "report.html"
    out, err = io.StringIO(), io.StringIO()
    cwd = os.getcwd()
    os.chdir(root)
    try:
        code = run(
            ["coverage-run", "--config", "gcc", "--source", "src/calc.c", "--gcov", str(gcov),
             "--analysis", str(project / "ana" / "analysis.json"), "--version-text", "gcc (GCC) 14.2.0",
             "--html", str(html)],
            stdout=out, stderr=err,
        )
    finally:
        os.chdir(cwd)
    assert code == 0, err.getvalue()
    text = html.read_text(encoding="utf-8")
    assert "coverage-run:src/calc.c" in text and root.as_posix() not in text
    assert "no outcomes to cover" in text and "outcome coverage incomplete" not in text


SHARED = "int a1(int x,int y){if(x&&y)return 1;return 0;} int b1(int x,int y){if(x||y)return 1;return 0;}\n"


def test_each_function_on_a_shared_line_keeps_its_own_conditions_and_lines(project):
    root = project / "my project"
    unit = root / "src" / "calc.c"
    unit.write_text(unit.read_text(encoding="utf-8") + SHARED, encoding="utf-8")
    model = Project.create(root, name="Demo", source_roots=["src"])
    create_environment(model, Environment("host", "gcc", "host", "cmocka", sources=("src/calc.c",)))
    _write_tests(project, PASSING)
    output = root / "build" / "ectt" / "host" / "results" / "u"
    code, out, err = _build_run(project, "--coverage", "--output", str(output))
    assert code == 0, err + out
    document = read_gcov_document((output / "ectt-coverage.gcov.json").read_bytes())
    owners = [c.function_name for f in document.files for line in f.lines for c in line.conditions]
    assert sorted(o for o in owners if o) == ["a1", "b1"], owners
    tree, problems = build_tree(model)
    names = {node.name: node.total for node in tree.walk() if node.kind == "function"}
    assert names.get("a1") == 1 and names.get("b1") == 1, (names, problems)


def test_a_library_among_the_sources_still_links_with_coverage(project):
    root = project / "my project"
    (root / "extra.c").write_text("int extra(void) { return 1; }\n", encoding="utf-8")
    subprocess.run(["gcc", "-c", "extra.c", "-o", "extra.o"], cwd=root, check=True)
    _write_tests(project, PASSING)
    code, out, err = _build_run(project, "--coverage", "--sources", '["src/offset.c", "extra.o"]')
    assert code == 0, err + out


def test_no_ascii_folder_anywhere_refuses_coverage_without_stray_folders(project, monkeypatch):
    import tempfile

    moved = project.parent / f"{project.name}-nonascii-\u00e9"
    shutil.copytree(project, moved)
    _write_tests(moved, PASSING)
    monkeypatch.setattr(tempfile, "gettempdir", lambda: str(moved))
    code, out, err = _build_run(moved, "--coverage")
    report = json.loads(out)
    assert code == 1 and report["outcome"] == "pass", err + out
    assert "ASCII" in report["coverage"]["reason"]
    assert not list(moved.parent.glob("*nonascii-\u00c3*"))

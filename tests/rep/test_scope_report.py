# verifies: TOOL-UIX-300, TOOL-REP-070
"""What a report says of itself. No compiler: results and coverage are written as the engine writes them."""

from __future__ import annotations

from pathlib import Path

import pytest

from ectt.prj.project import Project
from ectt.rep.scope_report import build_scope_report
from tests.rep.test_tree import OTHER, UNIT, _case, _gcov, _project, _record, _write_run


def _complete(tmp_path: Path, *extra: tuple[str, str], sources: tuple[str, ...] = (UNIT,)) -> Project:
    """Every source has a passing current result and coverage; ``extra`` are cases ``(id, unit)`` never run."""
    cases = [_case(f"c.{number}", "add", unit=source) for number, source in enumerate(sources)]
    strays = [_case(case_id, "add", unit=unit) for case_id, unit in extra]
    project = _project(tmp_path, [*cases, *strays], sources=sources)
    for number, (source, case) in enumerate(zip(sources, cases, strict=True)):
        _write_run(project, f"full-{number}", [_record(case, "pass")], unit=source)
        _gcov(project, [(1, "add", 1)], unit=source, name=f"doc-{number}")
    return project


def _partial(project: Project, unit: str = "") -> tuple[bool, list[str]]:
    report = build_scope_report(project, "host", unit, "text")
    assert report is not None
    return report.partial, report.notes


@pytest.mark.parametrize(
    "named",
    ["src/clac.c", "src/Calc.c", "src/calc.h", "src/" + "a" * 300 + ".c"],
    ids=["typo", "other-case", "header", "longer-than-a-file-name"],
)
@pytest.mark.parametrize("unit", ["", UNIT], ids=["environment", "unit"])
def test_a_case_left_out_for_how_it_names_its_unit_makes_the_report_partial(
    tmp_path: Path, named: str, unit: str
) -> None:
    """verifies: TOOL-REP-070 - it never ran, and the report must not read as complete."""
    project = _complete(tmp_path, ("c.stray", named))
    (project.root / "src/calc.h").write_text("int add(int a);\n", encoding="utf-8")

    partial, notes = _partial(project, unit)

    assert partial and any(named in note and "in no environment" in note for note in notes), notes


def test_cases_of_a_unit_that_no_environment_has_leave_a_report_complete(tmp_path: Path) -> None:
    """verifies: TOOL-REP-070 - that unit is in no scope, this one included."""
    cases = [_case("c.0", "add"), _case("c.io", "add", unit=OTHER)]
    project = _project(tmp_path, cases)
    (project.root / OTHER).write_text("int io;\n", encoding="utf-8")
    _write_run(project, "full", [_record(cases[0], "pass")])
    _gcov(project, [(1, "add", 1)])

    partial, notes = _partial(project)

    assert not partial and notes == [], notes


def test_a_report_of_one_unit_is_not_partial_for_another_units_stray_case(tmp_path: Path) -> None:
    """verifies: TOOL-REP-070 - ``src/Io.c`` is ``src/io.c`` where case does not count, so it is not of calc.c."""
    project = _complete(tmp_path, ("c.stray", "src/Io.c"), sources=(UNIT, OTHER))
    if not (project.root / "src/Io.c").is_file():
        pytest.skip("here the name is of no file, so it could be of any unit")

    assert _partial(project)[0] and _partial(project, OTHER)[0]
    assert _partial(project, UNIT) == (False, [])


def test_what_a_run_said_comes_before_the_cases_that_are_in_no_environment(tmp_path: Path) -> None:
    """verifies: TOOL-UIX-300 - the window shows only the first few notes."""
    project = _complete(tmp_path, ("c.stray", "src/clac.c"))
    _write_run(project, "full-0", [], status="build_failed", age=1)

    partial, notes = _partial(project)

    said = [number for number, note in enumerate(notes) if "the last build failed" in note]
    stray = [number for number, note in enumerate(notes) if "in no environment" in note]
    assert partial and said and stray and max(said) < min(stray), notes

"""Ranged and boundary-derived inputs, counted before they are made. verifies: TOOL-UIX-190."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QDialog

from ectt.gui.caseeditorpanel import CaseEditorPanel
from ectt.gui.rangedialog import RangeDialog
from ectt.gui.rangeplan import MOST_CASES, RangeEntry, plan
from ectt.gui.treemodel import Tree
from ectt.tcm.datacases import (
    DataDrivenTestCase,
    TestCaseExpected,
    TestCaseInputs,
    TestCasesFile,
    load_test_cases_file,
    refresh_digest,
    save_test_cases_file,
)
from tests.gui.test_nested_editor import _ectt, project  # noqa: F401  (a fixture)

U8 = {"kind": "int", "type": "unsigned char", "min": 0, "max": 255}
I32 = {"kind": "int", "type": "int", "min": -(2**31), "max": 2**31 - 1}


def test_a_range_is_counted_as_the_engine_expands_it() -> None:
    made = plan([RangeEntry("a", U8, "0", "10", "5"), RangeEntry("b", U8, "1", "2")])
    assert made.problem == ""
    assert made.count == 6 == len(made.rows)
    assert [row["a"] for row in made.rows] == ["0", "0", "5", "5", "10", "10"]


def test_boundary_values_and_the_invalid_ones_outside_what_the_type_holds() -> None:
    made = plan([RangeEntry("a", U8, "0", "10")], boundary=True, outside=True)
    assert [row["a"] for row in made.rows] == ["0", "1", "5", "9", "10", "11"]  # -1 is no unsigned char
    assert made.invalid == [False] * 5 + [True]
    assert made.left_out == 1


def test_boundary_combinations() -> None:
    entries = [RangeEntry("a", I32, "0", "10"), RangeEntry("b", I32, "0", "10")]
    assert plan(entries, boundary=True).count == 9  # one at a time: the nominal row, then 4 more each
    assert plan(entries, boundary=True, every_combination=True).count == 25


@pytest.mark.parametrize(
    "entry, named",
    [
        (RangeEntry("a", U8, "", "3"), "a"),
        (RangeEntry("a", U8, "3", "1"), "a"),
        (RangeEntry("a", U8, "0", "3", "0"), "a"),
        (RangeEntry("a", U8, "0", "300"), "300"),
        (RangeEntry("a", U8, "x", "3"), "a"),
    ],
)
def test_a_wrong_range_is_said_and_makes_nothing(entry: RangeEntry, named: str) -> None:
    for boundary in (False, True):
        if boundary and entry.step == "0":
            continue  # a boundary has no step
        made = plan([entry], boundary=boundary)
        assert named in made.problem and not made.rows and made.count == 0


def test_an_enormous_expansion_is_counted_without_being_made() -> None:
    made = plan([RangeEntry("a", I32, "0", "2000000000"), RangeEntry("b", I32, "0", "2000000000")])
    assert made.count == 2000000001**2 and not made.rows
    assert str(MOST_CASES) in made.problem


def panel_on(project: tuple[Path, Path]) -> CaseEditorPanel:  # noqa: F811
    root, analysis = project
    panel = CaseEditorPanel()
    panel.open_function(Tree(str(root), str(analysis), None, (), root), "src/calc.c", "add")  # type: ignore[arg-type]
    assert panel.session is not None
    return panel


@pytest.fixture
def adder(project: tuple[Path, Path]) -> tuple[Path, Path]:  # noqa: F811
    root, analysis = project
    (root / "src" / "calc.h").write_text("int add(int a, unsigned char b);\n", encoding="utf-8", newline="\n")
    (root / "src" / "calc.c").write_text(
        '#include "calc.h"\nint add(int a, unsigned char b) { return a + b; }\n', encoding="utf-8", newline="\n"
    )
    code, _, err = _ectt(
        "analyze", "--compdb", str(root / "compile_commands.json"), "--root", str(root), "--output", str(analysis.parent)
    )
    assert code == 0, err
    return project


def base_case(panel: CaseEditorPanel) -> None:
    panel.add()
    table = panel.table
    for title, value in (("a ", "1"), ("b ", "2"), ("returns", "3")):
        column = next(
            i for i in range(table.columnCount()) if table.horizontalHeaderItem(i).text().startswith(title)
        )
        table.item(0, column).setText(value)


def fill(dialog: RangeDialog, name: str, low: str, high: str) -> None:
    row = next(r for r in range(dialog.table.rowCount()) if dialog.table.item(r, 0).text().startswith(name))
    dialog.table.item(row, 1).setText(low)
    dialog.table.item(row, 2).setText(high)


def test_the_count_is_shown_before_anything_is_made(app_instance: QApplication, adder: tuple[Path, Path]) -> None:
    panel = panel_on(adder)
    base_case(panel)
    assert panel.ranges_button.isEnabled()
    dialog = RangeDialog(panel, panel.session, panel.session.rows()[0])
    assert not dialog.make_button.isEnabled()
    fill(dialog, "a ", "0", "3")
    assert "4" in dialog.make_button.text() and dialog.make_button.isEnabled()
    fill(dialog, "a ", "0", "100000")
    assert "100001" in dialog.message.text() and not dialog.make_button.isEnabled()
    dialog.reject()
    assert len(panel.session.rows()) == 1


def test_cancel_makes_and_writes_nothing(
    app_instance: QApplication, adder: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    panel = panel_on(adder)
    base_case(panel)
    assert panel.save()
    saved = adder[0] / panel.session.file
    before = saved.read_bytes()

    def cancel(dialog: RangeDialog) -> int:
        fill(dialog, "a ", "0", "3")
        return QDialog.DialogCode.Rejected

    monkeypatch.setattr(RangeDialog, "exec", cancel)
    panel.ranges_button.click()
    assert len(panel.session.rows()) == 1 and not panel.session.dirty and saved.read_bytes() == before


@pytest.mark.parametrize("boundary", [False, True])
def test_as_many_cases_are_saved_as_were_shown(
    app_instance: QApplication, adder: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch, boundary: bool
) -> None:
    panel = panel_on(adder)
    base_case(panel)
    shown: list[int] = []

    def accept(dialog: RangeDialog) -> int:
        dialog.boundary.setChecked(boundary)
        dialog.outside.setChecked(boundary)
        fill(dialog, "b ", "10", "20" if boundary else "12")
        shown.append(dialog.made.count)
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(RangeDialog, "exec", accept)
    panel.ranges_button.click()
    assert panel.save(), panel.message.text()
    cases = load_test_cases_file(adder[0] / panel.session.file).cases
    assert len(cases) == 1 + shown[0]
    made = cases[1:]
    assert [c.inputs.parameters["a"] for c in made] == ["1"] * shown[0]
    if boundary:
        assert [c.inputs.parameters["b"] for c in made] == ["9", "10", "11", "15", "19", "20", "21"]
        # Derivation never invents an expectation; the values outside are marked.
        assert all(c.expected.return_value is None for c in made)
        assert [c.robustness for c in made] == [True] + [False] * 5 + [True]
    else:
        assert [c.inputs.parameters["b"] for c in made] == ["10", "11", "12"]
        assert all(c.expected.return_value == "3" for c in made)


def test_a_copy_of_an_unsaved_robustness_case_keeps_the_mark(
    app_instance: QApplication, adder: tuple[Path, Path]
) -> None:
    panel = panel_on(adder)
    base_case(panel)
    session = panel.session
    assert session is not None
    (base,) = session.rows()
    session.mark_robust(base)
    session.copy(base)
    assert panel.save(), panel.message.text()
    assert [c.robustness for c in load_test_cases_file(adder[0] / session.file).cases] == [True, True]


def test_boundary_cases_keep_no_expected_value_without_an_editable_column(
    app_instance: QApplication, adder: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    """An expected element of a global the function does not access has no editable column."""
    root = adder[0]
    base = DataDrivenTestCase(
        "add.1", "src/calc.c", "add", TestCaseInputs({"a": "1", "b": "2"}),
        TestCaseExpected("3", {"g_data[0]": "1"}), (),
    )
    saved = root / "tests" / "calc.tests"
    save_test_cases_file(TestCasesFile("1", (refresh_digest(base),)), saved)
    panel = panel_on(adder)
    panel.table.setCurrentCell(0, 1)

    def accept(dialog: RangeDialog) -> int:
        dialog.boundary.setChecked(True)
        fill(dialog, "b ", "10", "20")
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(RangeDialog, "exec", accept)
    panel.ranges_button.click()
    assert panel.save(), panel.message.text()

    stored, *made = load_test_cases_file(saved).cases
    assert stored.expected.global_finals == {"g_data[0]": "1"}  # the base case is not touched
    assert made and all(c.expected.global_finals == {} and c.expected.return_value is None for c in made)


def test_a_saved_boundary_case_still_takes_a_float_expected_value(
    app_instance: QApplication, project: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch  # noqa: F811
) -> None:
    """Blanking the expected value must keep its tolerance, which no column can add back."""
    root, analysis = project
    (root / "src" / "calc.h").write_text(
        "extern float g_last;\nfloat half(int a);\n", encoding="utf-8", newline="\n"
    )
    (root / "src" / "calc.c").write_text(
        '#include "calc.h"\nfloat g_last;\nfloat half(int a) { g_last = a; return a * 0.5f; }\n',
        encoding="utf-8",
        newline="\n",
    )
    code, _, err = _ectt(
        "analyze", "--compdb", str(root / "compile_commands.json"), "--root", str(root), "--output", str(analysis.parent)
    )
    assert code == 0, err
    spec = {"absolute": "0.001"}
    base = DataDrivenTestCase(
        "half.1", "src/calc.c", "half", TestCaseInputs({"a": "2"}),
        TestCaseExpected("1.0", {"g_last": "2.0"}, comparison={"return": spec, "g_last": spec}), (),
    )
    saved = root / "tests" / "calc.tests"
    save_test_cases_file(TestCasesFile("1", (refresh_digest(base),)), saved)

    def open_panel() -> CaseEditorPanel:
        panel = CaseEditorPanel()
        panel.open_function(Tree(str(root), str(analysis), None, (), root), "src/calc.c", "half")  # type: ignore[arg-type]
        return panel

    def accept(dialog: RangeDialog) -> int:
        dialog.boundary.setChecked(True)
        fill(dialog, "a ", "0", "10")
        return QDialog.DialogCode.Accepted

    panel = open_panel()
    panel.table.setCurrentCell(0, 1)
    monkeypatch.setattr(RangeDialog, "exec", accept)
    panel.ranges_button.click()
    session = panel.session
    assert session is not None
    first = session.rows()[1]
    (g_last,) = [c for c in session.columns if c.section == "expected_globals"]
    assert session.set_value(first, g_last, "0.0") == ""  # a float global is given before the save
    assert panel.save(), panel.message.text()
    made = load_test_cases_file(saved).cases[1:]
    assert made[0].expected.global_finals == {"g_last": "0.0"} and made[0].expected.comparison["g_last"] == spec
    code, _, err = _ectt(  # the blank cases, tolerance and all, must not stop the harness
        "generate-harness", "--analysis", str(analysis), "--unit", "src/calc.c",
        "--output", str(root / "gen"), "--test-cases", str(saved),
    )
    assert code == 0, err

    panel = open_panel()
    session = panel.session
    assert session is not None
    case_id = made[1].case_id
    (returns,) = [c for c in session.columns if c.section == "return"]
    assert session.set_value(case_id, returns, "0.5") == ""
    assert panel.save(), panel.message.text()
    stored = next(c for c in load_test_cases_file(saved).cases if c.case_id == case_id)
    assert stored.expected.return_value == "0.5" and stored.expected.comparison == {"return": spec}

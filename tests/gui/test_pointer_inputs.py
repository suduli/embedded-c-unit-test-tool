"""Pointer inputs and output parameters. verifies: TOOL-UIX-150, TOOL-UIX-160, TOOL-UIX-170.

A pointer takes a number of elements, which are entered, and expected, in the tree. Ends in
a real gcc build: what the tab saves must compile and pass.
"""

from __future__ import annotations

import json
import os
import shutil
import time
from pathlib import Path

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QWheelEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QComboBox, QDialog, QLineEdit

from ectt.gui.caseeditor import CaseEditSession, Column
from ectt.gui.caseeditorpanel import CaseEditorPanel
from ectt.gui.rangedialog import RangeDialog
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
from ectt.tcm.valueshape import MOST_ELEMENTS
from tests.gui.test_nested_editor import (  # noqa: F401  (project is a fixture)
    FILE,
    _ectt,
    cell_named,
    editor_for,
    node,
    project,
    put,
    select,
)
from tests.gui.test_range_inputs import fill

UNIT = "src/calc.c"
HEADER = """typedef enum { SLOW, FAST } Mode;
typedef struct { int gain; Mode mode; } Cfg;
typedef unsigned char u8;
int fill(const Cfg *cfg, u8 *buf, int len, int *out);
int mean(const int *in, int arr[4], void *ctx, double *avg, Cfg *made);
"""
SOURCE = """#include "calc.h"
int fill(const Cfg *cfg, u8 *buf, int len, int *out)
{
    int i;
    for (i = 1; i < len; i++) {
        buf[i] = (u8)(buf[0] * cfg->gain);
    }
    *out = len;
    return cfg->mode == FAST;
}
int mean(const int *in, int arr[4], void *ctx, double *avg, Cfg *made)
{
    (void)ctx;
    arr[3] = in[0];
    *avg = (in[0] + in[1]) / 2.0;
    made->gain = in[1];
    return 0;
}
"""
IN, OUT = "parameters", "expected_out_parameters"


@pytest.fixture
def pointers(project: tuple[Path, Path]) -> tuple[Path, Path]:  # noqa: F811
    root, analysis = project
    (root / "src" / "calc.h").write_text(HEADER, encoding="utf-8", newline="\n")
    (root / "src" / "calc.c").write_text(SOURCE, encoding="utf-8", newline="\n")
    code, _, err = _ectt(
        "analyze", "--compdb", str(root / "compile_commands.json"), "--root", str(root), "--output", str(analysis.parent)
    )
    assert code == 0, err
    return project


def reopened(pointers: tuple[Path, Path], function: str = "fill") -> CaseEditSession:
    return CaseEditSession.open(str(pointers[0]), str(pointers[1]), UNIT, function)


def column(session: CaseEditSession, section: str, name: str) -> Column:
    return next(c for c in session.columns if (c.section, c.name) == (section, name))


def stored(
    pointers: tuple[Path, Path], function: str, parameters: dict[str, str], outputs: dict[str, str],
    comparison: dict[str, dict[str, str]] | None = None,
) -> CaseEditSession:
    """The function opened on a file that holds one case, ``c.1``."""
    case = DataDrivenTestCase(
        "c.1", UNIT, function, TestCaseInputs(parameters),
        TestCaseExpected(out_parameters=outputs, comparison=comparison or {}), (),
    )
    save_test_cases_file(TestCasesFile(1, (refresh_digest(case),)), pointers[0] / FILE)
    return reopened(pointers, function)


def in_file(pointers: tuple[Path, Path], session: CaseEditSession, case_id: str) -> DataDrivenTestCase:
    return next(c for c in load_test_cases_file(pointers[0] / session.file).cases if c.case_id == case_id)


def panel_on(pointers: tuple[Path, Path], function: str = "fill", add: bool = True) -> CaseEditorPanel:
    root, analysis = pointers
    panel = CaseEditorPanel()
    panel.open_function(Tree(str(root), str(analysis), None, (), root), UNIT, function)  # type: ignore[arg-type]
    assert panel.session is not None and panel.session.can_add, panel.message.text()
    if add:
        panel.add()
    return panel


def rows(panel: CaseEditorPanel) -> list[str]:
    return [panel.values.topLevelItem(i).text(0) for i in range(panel.values.topLevelItemCount())]


# -- the session ---------------------------------------------------------------


def test_the_columns_offer_the_outputs_but_not_of_a_const_pointee(pointers: tuple[Path, Path]) -> None:
    session = reopened(pointers, "mean")
    assert [c.name for c in session.columns if c.section == OUT] == ["arr", "avg", "made"]
    assert [c.section for c in session.columns][-3:] == [OUT] * 3  # after everything else
    held = stored(pointers, "mean", {"in": "[1]"}, {"in[0]": "4"})
    const = column(held, OUT, "in")
    assert not const.editable and held.why_not("c.1", const) == "the function cannot write to it"
    assert held.leaves("c.1", const) == {"[0]": "4"}


def test_elements_outputs_and_a_copy_survive_save_and_reopen(pointers: tuple[Path, Path]) -> None:
    session = reopened(pointers)
    case = session.add()
    buf, cfg = column(session, IN, "buf"), column(session, IN, "cfg")
    assert session.set_value(case, buf, " [ 8 ] ") == "" and session.value(case, buf) == "[8]"
    for where, path, text in (
        (buf, "[0]", "1"), (buf, "[7]", "2"), (column(session, OUT, "buf"), "[7]", "9"),
        (column(session, OUT, "buf"), "[1]", "5"),
    ):
        assert session.set_value(case, where, text, path) == ""
    session.set_value(case, cfg, "[1]")
    assert session.set_value(case, cfg, "FAST", "[0].mode") == ""
    assert session.set_value(case, buf, "300", "[1]") and session.set_value(case, cfg, "MEDIUM", "[0].mode")
    assert [p for p in session.problems(case) if "buf" in p or "cfg" in p] == []
    copy = session.copy(case)
    session.set_value(copy, buf, "[2]")
    assert session.save() == ""

    session = reopened(pointers)
    assert [c.name for c in session.columns if c.section == IN] == ["cfg", "buf", "len", "out"]
    assert session.leaves(case, buf) == {"[0]": "1", "[7]": "2"}
    assert in_file(pointers, session, case).inputs.parameters == {
        "buf": "[8]", "buf[0]": "1", "buf[7]": "2", "cfg": "[1]", "cfg[0].mode": "FAST",
    }
    made = in_file(pointers, session, copy)
    assert made.inputs.parameters == {"buf": "[2]", "buf[0]": "1", "cfg": "[1]", "cfg[0].mode": "FAST"}
    assert made.expected.out_parameters == {"buf[1]": "5"}


@pytest.mark.parametrize("text", ["NULL", "", "g_buf"])
def test_an_expression_or_a_blank_drops_the_elements_and_outputs(pointers: tuple[Path, Path], text: str) -> None:
    session = stored(pointers, "fill", {"buf": "[2]", "buf[0]": "1", "out": "[1]"}, {"buf[1]": "5", "out": "8"})
    buf, out = column(session, IN, "buf"), column(session, IN, "out")
    session.set_value("c.1", buf, text)
    session.set_value("c.1", out, text)
    assert session.leaves("c.1", buf) == {} == session.leaves("c.1", column(session, OUT, "buf"))
    assert session.save() == ""
    case = in_file(pointers, session, "c.1")
    assert case.inputs.parameters == ({"buf": text, "out": text} if text else {}) and not case.expected.out_parameters


@pytest.mark.parametrize("text", [f"[{MOST_ELEMENTS + 1}]", "[2000]", "[0]", "[x]", "[99999999999]", "[2"])
def test_a_wrong_count_is_refused_and_changes_nothing(pointers: tuple[Path, Path], text: str) -> None:
    session = stored(pointers, "fill", {"buf": "[2]", "buf[1]": "1"}, {})
    buf = column(session, IN, "buf")
    assert "buf" in session.set_value("c.1", buf, text)
    assert not session.dirty and session.leaves("c.1", buf) == {"[1]": "1"}


@pytest.mark.parametrize("between", ["[7]", "[1]", "NULL", ""])
def test_values_dropped_by_a_count_come_back_until_saved(pointers: tuple[Path, Path], between: str) -> None:
    session = stored(pointers, "fill", {"buf": "[8]", "buf[7]": "7", "cfg": "0", "len": "1", "out": "[1]"}, {"buf[7]": "9"})
    buf, out = column(session, IN, "buf"), column(session, OUT, "buf")
    assert session.set_value("c.1", buf, between) == "" and not session.leaves("c.1", buf)
    assert session.set_value("c.1", buf, "[8]") == ""
    assert session.leaves("c.1", buf) == {"[7]": "7"} and session.leaves("c.1", out) == {"[7]": "9"}
    assert not session.dirty
    session.set_value("c.1", buf, between)
    assert session.save() == ""
    session.set_value("c.1", buf, "[8]")
    assert not session.leaves("c.1", buf) and not session.leaves("c.1", out)


def test_a_plain_output_comes_back_too(pointers: tuple[Path, Path]) -> None:
    session = stored(pointers, "fill", {"buf": "0", "cfg": "0", "len": "1", "out": "[1]"}, {"out": "3"})
    out = column(session, IN, "out")
    session.set_value("c.1", out, "NULL")
    session.set_value("c.1", out, "[1]")
    assert not session.dirty


def test_nothing_is_expected_of_a_parameter_without_elements(pointers: tuple[Path, Path]) -> None:
    session = reopened(pointers, "mean")
    case = session.add()
    made, arr = column(session, OUT, "made"), column(session, OUT, "arr")
    assert "made" in session.why_not(case, made) and session.set_value(case, made, "1", "[0].gain")
    assert session.set_value(case, column(session, IN, "made"), "1", "[0].gain")  # no count either
    session.set_value(case, column(session, IN, "made"), "[1]")
    assert session.set_value(case, made, "1", "[0].gain") == ""
    assert session.set_value(case, made, "1", "[1].gain")  # beyond the count
    # A sized array has its own length, until it is given as an expression.
    assert session.set_value(case, arr, "7", "[3]") == ""
    assert session.set_value(case, column(session, IN, "arr"), "[4]") and session.leaves(case, arr) == {"[3]": "7"}
    session.set_value(case, column(session, IN, "arr"), "g_arr")
    assert session.leaves(case, arr) == {} and "arr" in session.why_not(case, arr)


def test_a_plain_output_is_the_first_element(pointers: tuple[Path, Path]) -> None:
    session = stored(pointers, "fill", {"out": "[2]", "len": "3"}, {"out": "8"})
    out = column(session, OUT, "out")
    assert session.value("c.1", out, "[0]") == "8" and session.leaves("c.1", out) == {"[0]": "8"}
    session.set_value("c.1", column(session, IN, "len"), "4")
    assert session.save() == "" and in_file(pointers, session, "c.1").expected.out_parameters == {"out": "8"}
    session.set_value("c.1", out, "9", "[0]")
    session.set_value("c.1", out, "1", "[1]")
    assert session.leaves("c.1", out) == {"[0]": "9", "[1]": "1"}
    assert session.save() == ""
    assert in_file(pointers, session, "c.1").expected.out_parameters == {"out": "9", "out[1]": "1"}
    session.set_value("c.1", out, "", "[0]")
    assert session.leaves("c.1", out) == {"[1]": "1"}


def test_a_file_holding_both_forms_is_left_with_one(pointers: tuple[Path, Path]) -> None:
    session = stored(pointers, "fill", {"out": "[1]"}, {"out": "8", "out[0]": "7"})
    session.set_value("c.1", column(session, OUT, "out"), "9", "[0]")
    assert session.save() == "" and in_file(pointers, session, "c.1").expected.out_parameters == {"out[0]": "9"}


@pytest.mark.parametrize("name", ["avg", "avg[0]"])
def test_a_float_output_needs_a_tolerance_and_keeps_it(pointers: tuple[Path, Path], name: str) -> None:
    session = stored(pointers, "mean", {"avg": "[2]"}, {name: "1.5"}, {name: {"absolute": "0.1"}})
    avg = column(session, OUT, "avg")
    assert "tolerance" in session.set_value("c.1", avg, "1.0", "[1]")
    assert session.set_value("c.1", avg, "2.5", "[0]") == "" and session.save() == ""
    expected = in_file(pointers, session, "c.1").expected
    assert expected.out_parameters == {name: "2.5"} and expected.comparison == {name: {"absolute": "0.1"}}


def test_clear_expected_clears_the_outputs_and_keeps_the_inputs(pointers: tuple[Path, Path]) -> None:
    session = stored(pointers, "fill", {"buf": "[2]", "buf[0]": "1", "out": "[1]"}, {"out": "8"})
    session.set_value("c.1", column(session, OUT, "buf"), "5", "[1]")
    session.clear_expected("c.1")
    assert session.save() == ""
    case = in_file(pointers, session, "c.1")
    assert case.expected.out_parameters == {} and case.inputs.parameters == {"buf": "[2]", "buf[0]": "1", "out": "[1]"}


def test_without_an_analysis_nothing_stored_is_lost(pointers: tuple[Path, Path]) -> None:
    parameters, outputs = {"buf": "[2]", "buf[0]": "1", "len": "3"}, {"out": "8", "buf[1]": "5"}
    stored(pointers, "fill", parameters, outputs)
    session = CaseEditSession.open(str(pointers[0]), "", UNIT, "fill")
    assert [(c.section, c.name) for c in session.columns] == [
        (IN, "buf"), (IN, "buf[0]"), (IN, "len"), (OUT, "buf[1]"), (OUT, "out"),
    ]
    session.set_value("c.1", column(session, IN, "len"), "2")
    assert session.save() == ""
    case = in_file(pointers, session, "c.1")
    assert case.inputs.parameters == {**parameters, "len": "2"} and case.expected.out_parameters == outputs


# -- the panel -----------------------------------------------------------------


def test_the_count_sizes_the_tree_and_the_outputs(app_instance: QApplication, pointers: tuple[Path, Path]) -> None:
    panel = panel_on(pointers)
    assert panel.elements_row.isHidden()
    select(panel, "buf out")
    assert panel.values.isHidden() and "buf" in cell_named(panel, "buf out").toolTip()
    select(panel, "buf (")
    assert not panel.elements_row.isHidden() and panel.values.isHidden() and panel.elements.value() == 0
    assert panel.elements.accessibleName() and "buf" in panel.elements.toolTip()
    panel.elements.setValue(8)
    assert rows(panel) == [f"[{i}]" for i in range(8)]
    put(panel, "1", "[0]")
    put(panel, "2", "[1]")
    assert cell_named(panel, "buf (").text() == "[8] [0]=1, [1]=2"
    put(panel, "256", "[2]")
    assert node(panel, "[2]").text(1) == "" and "256" in panel.message.text()
    select(panel, "buf out")
    assert panel.elements_row.isHidden() and len(rows(panel)) == 8
    put(panel, "5", "[1]")
    put(panel, "6", "[7]")
    assert cell_named(panel, "buf out").text() == "[1]=5, [7]=6"
    select(panel, "buf (")
    panel.elements.setValue(2)
    assert rows(panel) == ["[0]", "[1]"] and cell_named(panel, "buf out").text() == "[1]=5"
    panel.elements.setValue(0)
    assert panel.values.isHidden() and cell_named(panel, "buf (").text() == "" == cell_named(panel, "buf out").text()
    assert "buf" in panel.table.item(0, panel.table.columnCount() - 1).text()  # the notes: no value


def test_one_element_is_open_at_once_and_an_enumeration_is_a_list(
    app_instance: QApplication, pointers: tuple[Path, Path]
) -> None:
    panel = panel_on(pointers)
    select(panel, "cfg")
    cell_named(panel, "cfg").setText("[1]")
    assert panel.elements.value() == 1 and panel.values.topLevelItem(0).isExpanded()
    assert isinstance(editor_for(panel, "[0]", "mode"), QComboBox)
    put(panel, "FAST", "[0]", "mode")
    assert panel.values.topLevelItem(0).text(1) == "1"
    cell_named(panel, "cfg").setText("[2000]")
    assert "1024" in panel.message.text() and cell_named(panel, "cfg").text() == "[1] [0].mode=FAST"


def test_the_cell_is_edited_as_its_count_not_as_its_summary(
    app_instance: QApplication, pointers: tuple[Path, Path]
) -> None:
    panel = panel_on(pointers)
    panel.show()
    select(panel, "buf (")
    panel.elements.setValue(3)
    put(panel, "1", "[0]")
    put(panel, "2", "[2]")
    panel.table.editItem(cell_named(panel, "buf ("))
    editor = panel.table.findChild(QLineEdit)
    assert editor.text() == "[3]"
    panel._commit()
    assert cell_named(panel, "buf (").text() == "[3] [0]=1, [2]=2"
    panel.table.editItem(cell_named(panel, "buf ("))
    editor = panel.table.findChildren(QLineEdit)[-1]
    editor.selectAll()
    QTest.keyClicks(editor, "[2]")
    panel._commit()
    assert cell_named(panel, "buf (").text() == "[2] [0]=1" and panel.elements.value() == 2


def test_a_count_typed_digit_by_digit_drops_nothing(app_instance: QApplication, pointers: tuple[Path, Path]) -> None:
    panel = panel_on(pointers)
    panel.show()
    select(panel, "buf (")
    panel.elements.setValue(8)
    put(panel, "7", "[7]")
    assert panel.save()
    panel.elements.setFocus()
    panel.elements.selectAll()
    QTest.keyClicks(panel.elements, "16")
    assert cell_named(panel, "buf (").text() == "[8] [7]=7" and panel.save_button.isEnabled()
    at = QPointF(5, 5)
    QApplication.sendEvent(
        panel.elements,
        QWheelEvent(at, at, QPoint(), QPoint(0, -120), Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier,
                    Qt.ScrollPhase.NoScrollPhase, False),
    )
    assert panel.save()  # takes in the count still being typed
    assert panel.session is not None
    case = in_file(pointers, panel.session, "fill.1")
    assert case.inputs.parameters == {"buf": "[16]", "buf[7]": "7"}
    panel.elements.lineEdit().setText("3")
    select(panel, "len")  # a count left untaken is not given to another cell
    panel._commit()
    assert cell_named(panel, "len").text() == "" and not panel.session.dirty


def test_tab_goes_from_the_table_to_the_count_to_the_tree(
    app_instance: QApplication, pointers: tuple[Path, Path]
) -> None:
    panel = panel_on(pointers)
    panel.show()
    panel.activateWindow()
    assert QTest.qWaitForWindowActive(panel)
    select(panel, "buf (")
    panel.table.setFocus()
    for here, reached in ((panel.table, panel.elements), (panel.elements, panel.values)):
        assert here.hasFocus()
        if here is panel.elements:
            QTest.keyClicks(here, "2")  # the tree is only shown once this is taken in
        QTest.keyClick(here, Qt.Key.Key_Tab)
        assert reached.hasFocus()


def test_another_case_has_its_own_count(app_instance: QApplication, pointers: tuple[Path, Path]) -> None:
    panel = panel_on(pointers)
    select(panel, "buf (")
    panel.elements.setValue(2)
    panel.copy()
    select(panel, "buf (")
    panel.elements.setValue(4)
    assert cell_named(panel, "buf (").text() == "[4]"
    panel.table.setCurrentCell(1, panel.table.currentColumn())
    assert panel.elements.value() == 2 and len(rows(panel)) == 2
    buf = panel.table.currentColumn()
    panel.remove()
    panel._select(panel._id_at(0), buf)
    assert not panel.values.isHidden()
    panel.remove()
    assert not panel.table.rowCount() and panel.values.isHidden() and panel.elements_row.isHidden()


def test_ranged_cases_keep_the_count_and_the_elements(
    app_instance: QApplication, pointers: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    panel = panel_on(pointers)
    select(panel, "buf (")
    panel.elements.setValue(2)
    put(panel, "1", "[0]")
    select(panel, "buf out")
    put(panel, "5", "[1]")

    def accept(dialog: RangeDialog) -> QDialog.DialogCode:
        assert [c.name for c in dialog.columns] == ["len"]
        fill(dialog, "len", "1", "2")
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(RangeDialog, "exec", accept)
    panel.add_ranges()
    session = panel.session
    assert session is not None and len(session.rows()) == 3
    for case in session.rows()[1:]:
        assert session.value(case, column(session, IN, "buf")) == "[2]"
        assert session.leaves(case, column(session, IN, "buf")) == {"[0]": "1"}
        assert session.leaves(case, column(session, OUT, "buf")) == {"[1]": "5"}


def test_the_most_elements_do_not_block(app_instance: QApplication, pointers: tuple[Path, Path]) -> None:
    panel = panel_on(pointers, "mean")
    session = panel.session
    assert session is not None
    made, outputs = column(session, IN, "made"), column(session, OUT, "made")
    session.set_value("mean.1", made, f"[{MOST_ELEMENTS}]")
    for i in range(MOST_ELEMENTS):
        session._change("mean.1", made, f"[{i}].gain", "1")
        session._change("mean.1", outputs, f"[{i}].gain", "1")
    panel._fill()
    started = time.monotonic()
    select(panel, "made (")
    put(panel, "2", "[1023]", "gain")
    panel.elements.setValue(MOST_ELEMENTS - 1)
    taken = time.monotonic() - started
    assert len(rows(panel)) == MOST_ELEMENTS - 1 and taken < 5, taken


@pytest.mark.skipif(shutil.which("gcc") is None, reason="needs gcc on PATH")
def test_what_is_saved_builds_runs_and_passes(app_instance: QApplication, pointers: tuple[Path, Path]) -> None:
    root, analysis = pointers
    panel = panel_on(pointers)
    select(panel, "cfg")
    panel.elements.setValue(1)
    put(panel, "5", "[0]", "gain")
    put(panel, "FAST", "[0]", "mode")
    select(panel, "buf (")
    panel.elements.setValue(8)
    put(panel, "1", "[0]")
    cell_named(panel, "len").setText("8")
    cell_named(panel, "out (").setText("[1]")
    cell_named(panel, "returns").setText("1")
    select(panel, "buf out")
    put(panel, "1", "[0]")
    put(panel, "5", "[7]")
    select(panel, "out out")
    put(panel, "8", "[0]")
    assert panel.save(), panel.message.text()

    assert panel.session is not None
    saved = root / panel.session.file
    built = root.parent / f"{root.name}-build"
    code, out, err = _ectt(
        "generate-harness", "--analysis", str(analysis), "--unit", UNIT,
        "--output", str(built), "--test-cases", str(saved),
    )
    assert code == 0, out + err
    code, out, err = _ectt(
        "build-run", "--root", str(root), "--unit", UNIT, "--harness", str(built / "calc"),
        "--output", str(built / "out"), "--test-cases", str(saved), "--cflags", '["-Isrc"]',
    )
    assert code == 0, out + err
    results = json.loads((built / "out" / "results.json").read_text(encoding="utf-8"))
    assert [(r["test_id"], r["outcome"]) for r in results["results"]] == [("fill.1", "pass")], out

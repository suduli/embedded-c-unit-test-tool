"""The nested, type-aware value editor. verifies: TOOL-UIX-160, TOOL-UIX-170.

Ends in a real gcc build: what the tree saves must compile and pass.
"""

from __future__ import annotations

import io
import json
import os
import shutil
from pathlib import Path

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QStyleOptionViewItem,
    QTreeWidgetItem,
)

from ectt.cli.dispatch import run
from ectt.gui.caseeditor import CaseEditSession
from ectt.gui.caseeditorpanel import CaseEditorPanel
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
from ectt.tcm.valueshape import value_problem
from tests.rep.test_tree import _project

HEADER = """typedef enum { MODE_IDLE, MODE_ACTIVE, MODE_FAULT } Mode_t;
typedef union { unsigned int raw; struct { unsigned char r, g; } ch; } Pixel_t;
typedef struct { Mode_t mode; Pixel_t pixel; int samples[3]; const int id; float gain; } Actuator_t;
typedef struct { Actuator_t act[2]; int *ptr; long double wide; enum { ON, OFF } flag; } Frame_t;
extern Frame_t g_frame;
extern int g_data[2];
int use(Frame_t fr, int buf[4], Mode_t md, int data[], float scale);
"""
SOURCE = """#include "calc.h"
Frame_t g_frame;
int g_data[2] = {0, 0};
int use(Frame_t fr, int buf[4], Mode_t md, int data[], float scale)
{
    (void)data;
    (void)scale;
    g_frame.act[1].samples[2] = fr.act[1].samples[2] + buf[3];
    g_frame.act[0].mode = md;
    return (int)fr.act[0].pixel.ch.g + fr.act[0].id;
}
"""
FILE = "tests/calc.tests"


def _ectt(*argv: str) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    code = run(list(argv), stdout=out, stderr=err)
    return code, out.getvalue(), err.getvalue()


@pytest.fixture
def project(tmp_path: Path) -> tuple[Path, Path]:
    _project(tmp_path, [])
    (tmp_path / FILE).unlink()
    (tmp_path / "src" / "calc.h").write_text(HEADER, encoding="utf-8", newline="\n")
    (tmp_path / "src" / "calc.c").write_text(SOURCE, encoding="utf-8", newline="\n")
    compdb = tmp_path / "compile_commands.json"
    command = {"directory": str(tmp_path), "file": "src/calc.c", "arguments": ["gcc", "-c", "src/calc.c", "-Isrc"]}
    compdb.write_text(json.dumps([command]), encoding="utf-8")
    out = tmp_path.parent / f"{tmp_path.name}-analysis"
    code, _, err = _ectt("analyze", "--compdb", str(compdb), "--root", str(tmp_path), "--output", str(out))
    assert code == 0, err
    return tmp_path, out / "analysis.json"


def opened(project: tuple[Path, Path]) -> CaseEditorPanel:
    root, analysis = project
    panel = CaseEditorPanel()
    tree = Tree(str(root), str(analysis), None, (), root)  # type: ignore[arg-type]  # the panel reads root and analysis
    panel.open_function(tree, "src/calc.c", "use")
    assert panel.session is not None and panel.session.can_add, panel.message.text()
    panel.add()
    return panel


def select(panel: CaseEditorPanel, title_start: str) -> None:
    table = panel.table
    column = next(
        i for i in range(table.columnCount()) if table.horizontalHeaderItem(i).text().startswith(title_start)
    )
    table.setCurrentCell(0, column)


def node(panel: CaseEditorPanel, *names: str) -> QTreeWidgetItem:
    tree = panel.values
    items = [tree.topLevelItem(i) for i in range(tree.topLevelItemCount())]
    found = None
    for name in names:
        found = next(item for item in items if item.text(0) == name)
        tree.expandItem(found)
        items = [found.child(i) for i in range(found.childCount())]
    assert found is not None
    return found


def put(panel: CaseEditorPanel, value: str, *names: str) -> None:
    node(panel, *names).setText(1, value)


def editor_for(panel: CaseEditorPanel, *names: str):  # type: ignore[no-untyped-def]
    item = node(panel, *names)
    index = panel.values.indexFromItem(item, 1)
    return panel.values.itemDelegate().createEditor(panel.values, QStyleOptionViewItem(), index)


def test_the_tree_is_shown_for_a_structured_column_only(
    app_instance: QApplication, project: tuple[Path, Path]
) -> None:
    panel = opened(project)
    select(panel, "fr")
    assert not panel.values.isHidden()
    assert node(panel, "act", "[1]", "pixel", "ch", "g").flags() & Qt.ItemFlag.ItemIsEditable
    select(panel, "md")
    assert panel.values.isHidden()


def test_enumerations_are_a_list_of_names(app_instance: QApplication, project: tuple[Path, Path]) -> None:
    panel = opened(project)
    select(panel, "fr")
    editor = editor_for(panel, "act", "[0]", "mode")
    assert isinstance(editor, QComboBox)
    assert [editor.itemText(i) for i in range(editor.count())] == ["", "MODE_IDLE", "MODE_ACTIVE", "MODE_FAULT"]


@pytest.mark.parametrize(
    "path, value",
    [
        (("act", "[0]", "pixel", "ch", "g"), "256"),
        (("act", "[0]", "pixel", "ch", "g"), "-1"),
        (("act", "[0]", "samples", "[0]"), "1.5"),
        (("act", "[0]", "samples", "[0]"), "12abc"),
        (("act", "[0]", "samples", "[0]"), '"text"'),
        (("act", "[0]", "samples", "[0]"), "1; x"),
        (("act", "[0]", "mode"), "7"),
    ],
)
def test_an_invalid_literal_is_refused_with_a_reason(
    app_instance: QApplication, project: tuple[Path, Path], path: tuple[str, ...], value: str
) -> None:
    panel = opened(project)
    select(panel, "fr")
    put(panel, value, *path)
    assert node(panel, *path).text(1) == ""
    assert path[-1].strip("[]") in panel.message.text()


def test_choosing_another_union_member_drops_the_first(
    app_instance: QApplication, project: tuple[Path, Path]
) -> None:
    panel = opened(project)
    select(panel, "fr")
    put(panel, "5", "act", "[0]", "pixel", "raw")
    put(panel, "9", "act", "[0]", "pixel", "ch", "g")
    assert node(panel, "act", "[0]", "pixel", "raw").text(1) == ""
    put(panel, "4", "act", "[0]", "pixel", "raw")
    assert node(panel, "act", "[0]", "pixel", "ch", "g").text(1) == ""


@pytest.mark.skipif(shutil.which("gcc") is None, reason="needs gcc on PATH")
def test_what_is_saved_builds_runs_and_passes(app_instance: QApplication, project: tuple[Path, Path]) -> None:
    root, analysis = project
    panel = opened(project)
    select(panel, "fr")
    put(panel, "MODE_ACTIVE", "act", "[0]", "mode")
    put(panel, "9", "act", "[0]", "pixel", "ch", "g")
    put(panel, "33", "act", "[0]", "id")  # a const member can only be initialised
    put(panel, "0.5", "act", "[0]", "gain")
    put(panel, "40", "act", "[1]", "samples", "[2]")
    select(panel, "buf")
    put(panel, "2", "[3]")
    cell = lambda start: next(  # noqa: E731
        panel.table.item(0, i)
        for i in range(panel.table.columnCount())
        if panel.table.horizontalHeaderItem(i).text().startswith(start)
    )
    cell("md").setText("MODE_FAULT")
    cell("data").setText("g_data")
    cell("scale").setText("1e-3")
    cell("returns").setText("42")
    select(panel, "g_frame after")
    put(panel, "ON", "flag")
    put(panel, "42", "act", "[1]", "samples", "[2]")
    put(panel, "MODE_FAULT", "act", "[0]", "mode")
    assert panel.save(), panel.message.text()

    assert panel.session is not None
    saved = root / panel.session.file
    (case,) = load_test_cases_file(saved).cases
    assert case.inputs.parameters == {
        "fr.act[0].mode": "MODE_ACTIVE",
        "fr.act[0].pixel.ch.g": "9",
        "fr.act[0].id": "33",
        "fr.act[0].gain": "0.5",
        "fr.act[1].samples[2]": "40",
        "buf[3]": "2",
        "md": "MODE_FAULT",
        "data": "g_data",
        "scale": "1e-3",
    }
    built = root.parent / f"{root.name}-build"
    code, out, err = _ectt(
        "generate-harness", "--analysis", str(analysis), "--unit", "src/calc.c",
        "--output", str(built), "--test-cases", str(saved),
    )
    assert code == 0, out + err
    code, out, err = _ectt(
        "build-run", "--root", str(root), "--unit", "src/calc.c", "--harness", str(built / "calc"),
        "--output", str(built / "out"), "--test-cases", str(saved), "--cflags", '["-Isrc"]',
    )
    assert code == 0, out + err
    results = json.loads((built / "out" / "results.json").read_text(encoding="utf-8"))
    assert [(r["test_id"], r["outcome"]) for r in results["results"]] == [("use.1", "pass")], out


def test_a_stored_path_is_shown_in_its_tree_again(app_instance: QApplication, project: tuple[Path, Path]) -> None:
    root, analysis = project
    panel = opened(project)
    select(panel, "fr")
    put(panel, "7", "act", "[1]", "samples", "[0]")
    select(panel, "buf")
    put(panel, "1", "[0]")
    next(
        panel.table.item(0, i)
        for i in range(panel.table.columnCount())
        if panel.table.horizontalHeaderItem(i).text().startswith("md")
    ).setText("MODE_IDLE")
    assert panel.save(), panel.message.text()

    session = CaseEditSession.open(str(root), str(analysis), "src/calc.c", "use")
    titles = [column.name for column in session.columns if column.section == "parameters"]
    assert titles == ["fr", "buf", "md", "data", "scale"]
    fr = session.columns[0]
    (case_id,) = session.rows()
    assert session.value(case_id, fr, ".act[1].samples[0]") == "7"
    assert [p for p in session.problems(case_id) if "data" not in p and "scale" not in p] == []


@pytest.mark.parametrize(
    "parameters, named",
    [
        ({"fr.act[0].pixel.raw": "1", "fr.act[0].pixel.ch.g": "2"}, "two members of the union"),
        ({"fr.act[2].mode": "MODE_IDLE"}, "no member or element"),
        ({"fr.act[0].nope": "1"}, "no member or element"),
        ({"fr": "x", "fr.act[0].mode": "MODE_IDLE"}, "unknown"),
        ({"fr.act[0].mode": "0; abort()"}, "not a plain C value"),
    ],
)
def test_the_generator_refuses_a_path_it_cannot_carry_out(
    project: tuple[Path, Path], parameters: dict[str, str], named: str
) -> None:
    root, analysis = project
    case = DataDrivenTestCase(
        "use.1", "src/calc.c", "use", TestCaseInputs({"buf[0]": "1", "md": "MODE_IDLE", "data": "g_data", "scale": "1", **parameters}, {}),
        TestCaseExpected(), (),
    )
    save_test_cases_file(TestCasesFile(1, (refresh_digest(case),)), root / FILE)
    code, out, err = _ectt(
        "generate-harness", "--analysis", str(analysis), "--unit", "src/calc.c",
        "--output", str(root.parent / f"{root.name}-refused"), "--test-cases", str(root / FILE),
    )
    assert code != 0 and named in out + err, out + err


@pytest.mark.parametrize("value", ["1e-3", "-1.5e+3", "0x1p-3", "2 * 1e-3", ".5f", "3", "F_MAX"])
def test_ordinary_float_literals_are_accepted(value: str) -> None:
    assert value_problem({"kind": "float", "type": "float"}, value) == ""


@pytest.mark.parametrize("value", ["1.2.3", "1e", "12abc"])
def test_a_broken_float_literal_is_refused(value: str) -> None:
    assert value_problem({"kind": "float", "type": "float"}, value)


@pytest.mark.parametrize("member", ["ptr", "wide"])
def test_a_global_member_the_harness_cannot_carry_is_not_editable(
    app_instance: QApplication, project: tuple[Path, Path], member: str
) -> None:
    panel = opened(project)
    for title in ("g_frame before", "g_frame after"):
        if not any(panel.table.horizontalHeaderItem(i).text().startswith(title) for i in range(panel.table.columnCount())):
            continue
        select(panel, title)
        assert not node(panel, member).flags() & Qt.ItemFlag.ItemIsEditable
    assert panel.session is not None
    column = next(c for c in panel.session.columns if c.name == "g_frame")
    assert panel.session.set_value(panel.session.rows()[0], column, "0", f".{member}")
    assert not panel.session.value(panel.session.rows()[0], column, f".{member}")


def cell_named(panel: CaseEditorPanel, start: str):  # type: ignore[no-untyped-def]
    table = panel.table
    return next(
        table.item(0, i) for i in range(table.columnCount()) if table.horizontalHeaderItem(i).text().startswith(start)
    )


def test_an_array_parameter_still_takes_a_whole_expression(
    app_instance: QApplication, project: tuple[Path, Path]
) -> None:
    panel = opened(project)  # ``opened`` asserts that Add is offered, unsized array and all
    assert cell_named(panel, "data").flags() & Qt.ItemFlag.ItemIsEditable
    assert cell_named(panel, "buf").flags() & Qt.ItemFlag.ItemIsEditable
    session = panel.session
    assert session is not None
    (case_id,) = session.rows()
    buf = next(c for c in session.columns if c.name == "buf")
    cell_named(panel, "buf").setText("g_data")
    assert session.value(case_id, buf) == "g_data"
    select(panel, "buf")
    put(panel, "2", "[0]")
    assert session.value(case_id, buf) == "" and session.leaves(case_id, buf) == {"[0]": "2"}
    assert not cell_named(panel, "buf").flags() & Qt.ItemFlag.ItemIsEditable  # a summary is no value
    put(panel, "", "[0]")
    cell_named(panel, "buf").setText("g_data")
    assert session.value(case_id, buf) == "g_data"
    session.set_value(case_id, buf, "1", "[1]")
    session.set_value(case_id, buf, "g_data")
    assert session.leaves(case_id, buf) == {}

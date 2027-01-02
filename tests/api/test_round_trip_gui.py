# verifies: TOOL-UIX-330
"""Round trip, window leg: what the window saves is what the command line writes for the same edit (WP-API-03).

Each side works on its own copy of one project, in folders of the same name. The window is driven through its
widgets. The command lines are written out here by hand and run in another process; they are never copied from the
window's Console. What the window saves without a command is listed in ``docs/verification/WP-API-03-analysis.md``.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QFileDialog, QMessageBox

from ectt.gui.projectpanel import EnvironmentDialog
from ectt.gui.window import MainWindow
from ectt.tcm.datacases import load_test_cases_file, save_test_cases_file

# The window tests' own fixtures: one application, private settings, no animation.
from tests.gui.conftest import _application, _free_windows, _own_settings  # noqa: F401
from tests.gui.test_case_editor_panel import node_named
from tests.gui.test_generate_report import _wait
from tests.gui.test_nested_editor import put, select

pytestmark = pytest.mark.skipif(shutil.which("gcc") is None or shutil.which("gcov") is None, reason="needs gcc and gcov")

CALC, OTHER = "src/calc.c", "src/other.c"
SOURCES = {
    "src/calc.h": "struct pair { int a; int b; };\nint add(int a, int b);\nint sum(struct pair p);\n",
    CALC: '#include "calc.h"\nint add(int a, int b)\n{\n    return a + b;\n}\n'
          "int sum(struct pair p)\n{\n    return p.a + p.b;\n}\n",
    OTHER: "int other(int x)\n{\n    return x;\n}\n",
}


def cli(*argv: str) -> str:
    command = [sys.executable, "-m", "ectt.cli", *argv]
    done = subprocess.run(command, check=False, capture_output=True, text=True, encoding="utf-8")
    assert done.returncode == 0, f"{argv[0]}: {done.stderr}{done.stdout}"
    return done.stdout


class Side:
    """One copy of the project: its root and the analysis of it, made before anything is compared."""

    def __init__(self, base: Path) -> None:
        self.base = base
        self.root = base / "my project é"
        for name, text in SOURCES.items():
            (self.root / name).parent.mkdir(parents=True, exist_ok=True)
            (self.root / name).write_text(text, encoding="utf-8", newline="\n")
        compdb = [{"directory": str(self.root), "file": unit, "arguments": ["gcc", "-c", unit]}
                  for unit in (CALC, OTHER)]
        (base / "compile_commands.json").write_text(json.dumps(compdb), encoding="utf-8")
        cli("analyze", "--compdb", str(base / "compile_commands.json"), "--root", str(self.root),
            "--output", str(base / "ana"), "--system-headers-from", "gcc")
        self.analysis = str(base / "ana" / "analysis.json")

    def saved(self) -> dict[str, bytes]:
        """Every file of the project but the build output, byte for byte."""
        return {path.relative_to(self.root).as_posix(): path.read_bytes() for path in self.root.rglob("*")
                if path.is_file() and path.relative_to(self.root).parts[0] != "build"}

    def save_cases(self, edits: list[dict[str, Any]], remove: list[str] | None = None, unit: str = CALC) -> None:
        """What a person at the command line does: look, then save against the digest just seen."""
        shown = json.loads(cli("test-case-show", "--root", str(self.root), "--unit", unit))
        argv = ["test-case-save", "--root", str(self.root), "--file", shown["file"], "--digest", shown["digest"],
                "--edits", json.dumps(edits)]
        if remove:
            argv += ["--remove", json.dumps(remove)]
        cli(*argv)


def same(window_side: Side, cli_side: Side, step: str) -> None:
    ours, theirs = window_side.saved(), cli_side.saved()
    assert sorted(ours) == sorted(theirs), step
    for name in ours:
        assert ours[name] == theirs[name], f"{step}: {name}"


@pytest.fixture
def window() -> Iterator[MainWindow]:
    made = MainWindow()
    yield made
    made.close()


def fill_dialog(monkeypatch: pytest.MonkeyPatch, **values: Any) -> None:
    """Answer the next environment dialog the way a person does: type into it and press OK."""

    def answered(dialog: EnvironmentDialog) -> QDialog.DialogCode:
        if "name" in values:
            dialog.name.setText(values["name"])
        if "sources" in values:
            dialog.sources.setPlainText(values["sources"])
        if "sanitize" in values:
            dialog.sanitize.setChecked(values["sanitize"])
        for key in ("toolchain", "target", "coverage", "framework"):
            if key in values:
                dialog.combos[key].setCurrentText(values[key])
                assert dialog.combos[key].currentText() == values[key]  # not a choice: the box would keep its own
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(EnvironmentDialog, "exec", answered)


def choose_environment(window: MainWindow, name: str) -> None:
    listed = window.project.environments
    for row in range(listed.count()):
        if listed.item(row).data(Qt.ItemDataRole.UserRole)["name"] == name:
            listed.setCurrentRow(row)
            return
    raise AssertionError(f"no environment {name} in the window")


def edit(window: MainWindow, side: Side, function: str) -> None:
    """Open the Test cases tab on ``function``, from the tree read afresh."""
    window.tree.analysis.setText(side.analysis)
    assert window.tree.load()
    window.tree.view.setCurrentIndex(node_named(window, function))
    window.tree.edit_button.click()
    assert window.tabs.currentWidget() is window.editor and window.editor.session is not None
    window.editor.reload_button.click()


def put_cell(window: MainWindow, case_id: str, title: str, text: str) -> None:
    table = window.editor.table
    column = next(i for i in range(table.columnCount()) if table.horizontalHeaderItem(i).text().startswith(title))
    row = next(i for i in range(table.rowCount()) if table.item(i, 0).text() == case_id)
    table.item(row, column).setText(text)


def save(window: MainWindow) -> None:
    window.editor.save_button.click()
    assert window.editor.session is not None and not window.editor.session.dirty, window.editor.message.text()


def case_edit(case_id: str, function: str, returns: str | None = None, **more: Any) -> dict[str, Any]:
    parameters = {key.replace("_", "."): value for key, value in more.pop("parameters", {}).items()}
    edit_of: dict[str, Any] = {"id": case_id, "unit": CALC, "function": function, **more}
    if parameters:
        edit_of["parameters"] = parameters
    if returns is not None:
        edit_of["return"] = returns
    return edit_of


def test_what_the_window_saves_is_what_the_command_line_writes(
    tmp_path: Path, window: MainWindow, monkeypatch: pytest.MonkeyPatch
) -> None:
    ours, theirs = Side(tmp_path / "window"), Side(tmp_path / "cli")
    at = ["--root", str(theirs.root)]

    # New project: the Project tab's button and its folder dialog.
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *_args: str(ours.root))
    window.project.choose_new()
    assert window.project.session.is_open, window.project.status.text()
    cli("project-create", *at)
    same(ours, theirs, "new project")

    # Environments: added, changed and deleted through the dialog.
    host = ["--toolchain", "gcc", "--target", "host", "--framework", "unity"]
    units = json.dumps([CALC, OTHER])
    fill_dialog(monkeypatch, name="host", sources=f"{CALC}\n{OTHER}", toolchain="gcc", target="host",
                framework="unity", coverage="line")
    window.project.add_dialog()
    cli("environment-create", *at, "--name", "host", *host, "--coverage", "line", "--sources", units)
    same(ours, theirs, "environment added")

    choose_environment(window, "host")
    fill_dialog(monkeypatch, coverage="branch")
    window.project.edit_dialog()
    cli("environment-update", *at, "--name", "host", *host, "--coverage", "branch", "--sources", units)
    same(ours, theirs, "environment changed")

    fill_dialog(monkeypatch, name="spare", sources=CALC, sanitize=True, coverage="line")
    window.project.add_dialog()
    cli("environment-create", *at, "--name", "spare", *host, "--coverage", "line", "--sources",
        json.dumps([CALC]), "--sanitize")
    same(ours, theirs, "second environment added")

    choose_environment(window, "spare")
    monkeypatch.setattr(QMessageBox, "question", lambda *_args: QMessageBox.StandardButton.Yes)
    window.project.delete_selected()
    cli("environment-delete", *at, "--name", "spare")
    same(ours, theirs, "environment deleted")

    # Scope: the Scope tab, two ticked units and a name.
    assert window.scope.load_analysis(ours.analysis), window.scope.status.text()
    for row in range(window.scope.units.count()):
        window.scope.units.item(row).setCheckState(Qt.CheckState.Checked)
    window.scope.name.setText("drivers")
    window.scope.update_save()
    window.scope.save_button.click()
    cli("scope-create", *at, "--name", "drivers", "--members", units)
    same(ours, theirs, "scope saved")
    assert "scopes/drivers.scope" in ours.saved()

    # Test cases: a new file, then a requirement link, which only a hand edit can make.
    edit(window, ours, "add")
    window.editor.add_button.click()
    for title, text in (("a", "1"), ("b", "2"), ("returns", "3")):
        put_cell(window, "add.1", title, text)
    save(window)
    theirs.save_cases([case_edit("add.1", "add", "3", parameters={"a": "1", "b": "2"})])
    same(ours, theirs, "first case")
    assert window.editor.session is not None
    tests_file = window.editor.session.file  # where the engine puts a unit's first case

    for side in (ours, theirs):
        path = side.root / tests_file
        held = load_test_cases_file(path)
        save_test_cases_file(replace(held, cases=(replace(held.cases[0], requirements=("R1",)),)), path)

    # Copy, edit, add, in one save; the link must survive it.
    edit(window, ours, "add")
    window.editor._select("add.1")
    window.editor.copy_button.click()
    put_cell(window, "add.2", "a", "5")
    put_cell(window, "add.2", "returns", "7")
    put_cell(window, "add.1", "a", "10")
    put_cell(window, "add.1", "returns", "12")
    window.editor.add_button.click()
    for title, text in (("a", "0"), ("b", "0"), ("returns", "0")):
        put_cell(window, "add.3", title, text)
    save(window)
    theirs.save_cases([
        case_edit("add.1", "add", "12", parameters={"a": "10"}),
        case_edit("add.2", "add", "7", parameters={"a": "5"}, copy_of="add.1"),
        case_edit("add.3", "add", "0", parameters={"a": "0", "b": "0"}),
    ])
    same(ours, theirs, "copied, edited and added")
    assert load_test_cases_file(ours.root / tests_file).cases[0].requirements == ("R1",)

    window.editor._select("add.3")
    window.editor.remove_button.click()
    save(window)
    theirs.save_cases([], remove=["add.3"])
    same(ours, theirs, "case removed")

    # A structured value, typed into the value tree.
    edit(window, ours, "sum")
    window.editor.add_button.click()
    select(window.editor, "p")
    put(window.editor, "3", "a")
    put(window.editor, "4", "b")
    put_cell(window, "sum.1", "returns", "7")
    save(window)
    theirs.save_cases([case_edit("sum.1", "sum", "7", parameters={"p_a": "3", "p_b": "4"})])
    same(ours, theirs, "structured value")

    # The other way round: the window opens what the command line wrote, and the command line edits the window's.
    assert window.project.open_project(str(theirs.root)), window.project.status.text()
    edit(window, theirs, "add")
    put_cell(window, "add.1", "b", "4")
    put_cell(window, "add.1", "returns", "14")
    save(window)
    ours.save_cases([case_edit("add.1", "add", "14", parameters={"b": "4"})])
    same(ours, theirs, "edited the other way round")

    # The tree's report: the same data as project-tree, pretty-printed by the window.
    assert window.project.open_project(str(ours.root))
    window.tree.analysis.setText(ours.analysis)
    assert window.tree.load()
    window.tree.view.setCurrentIndex(node_named(window, "add"))
    node = window.tree.selected()
    assert node is not None
    report = tmp_path / "report.json"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_args: (str(report), ""))
    assert window.tree.save_report()
    printed = json.loads(cli("project-tree", "--root", str(ours.root), "--analysis", ours.analysis, "--node", node.id))
    assert report.read_bytes() == (json.dumps(printed, sort_keys=True, indent=1) + "\n").encode("utf-8")

    # Run: the harness the window generates is the one the command line generates.
    window.tree.view.setCurrentIndex(node_named(window, CALC))
    window.tree.run_button.click()
    _wait(lambda: not window.tree.running)
    (made,) = (ours.root / "build").rglob("harness.c")
    by_hand = theirs.root / made.parent.parent.relative_to(ours.root)
    cli("generate-harness", "--analysis", theirs.analysis, "--unit", CALC, "--output", str(by_hand),
        "--test-cases", str(theirs.root / tests_file), "--reuse-stubs")
    names = sorted(path.name for path in made.parent.iterdir())
    assert names == sorted(path.name for path in (by_hand / made.parent.name).iterdir())
    for name in names:
        assert (made.parent / name).read_bytes() == (by_hand / made.parent.name / name).read_bytes(), name

    # And what the window saved builds, runs and passes from the command line.
    harness, results = tmp_path / "harness", tmp_path / "results"
    cli("generate-harness", "--analysis", ours.analysis, "--unit", CALC, "--output", str(harness),
        "--test-cases", str(ours.root / tests_file))
    ran = json.loads(cli("build-run", "--root", str(ours.root), "--unit", CALC, "--harness", str(harness / "calc"),
                         "--test-cases", str(ours.root / tests_file), "--output", str(results)))
    assert ran["outcome"] == "pass", ran

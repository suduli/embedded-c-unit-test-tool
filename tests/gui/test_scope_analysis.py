# verifies: TOOL-UIX-150, TOOL-UIX-080
"""An analysis loaded on the Scope tab reaches the project tree, so a function without tests can be edited."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import QModelIndex, Qt
from PySide6.QtWidgets import QApplication

from ectt.core.text import message as text_for
from ectt.gui.engine import call
from ectt.gui.window import MainWindow
from ectt.prj.environments import Environment, create_environment
from ectt.prj.project import Project

UNIT = "src/calc.c"


def _project(folder: Path) -> tuple[str, str]:
    """A project with one unit and no tests, and the path of its analysis."""
    root = folder / "project"
    (root / "src").mkdir(parents=True)
    (root / UNIT).write_text("int add(int a, int b) { return a + b; }\n", encoding="utf-8")
    create_environment(
        Project.create(root, name="Demo"), Environment("host", "gcc", "host", "unity", sources=(UNIT,))
    )
    database = folder / "compile_commands.json"
    compdb = [{"directory": str(root), "file": UNIT, "arguments": ["gcc", "-c", UNIT]}]
    database.write_text(json.dumps(compdb), encoding="utf-8")
    done = call(["analyze", "--compdb", str(database), "--root", str(root), "--output", str(folder / "ana")])
    assert done.ok, done.error
    return str(root), str(folder / "ana" / "analysis.json")


def _rows(window: MainWindow, name: str) -> list[QModelIndex]:
    model = window.tree.model
    exact = Qt.MatchFlag.MatchExactly | Qt.MatchFlag.MatchRecursive
    return [item.index() for item in model.findItems(name, exact)]


@pytest.mark.parametrize("first", ["project", "analysis"])
def test_an_analysis_loaded_on_scope_lists_functions_whose_inputs_can_be_edited(
    app_instance: QApplication, tmp_path: Path, first: str
) -> None:
    root, analysis = _project(tmp_path)
    window = MainWindow()
    if first == "project":
        assert window.project.open_project(root) and window.tree.wait_loaded()
        assert _rows(window, UNIT) and not _rows(window, "add")
        assert text_for("gui.tree.no_functions") in window.tree.message.text()
        assert window.scope.load_analysis(analysis)
        assert window.tree.loading  # in other processes: the window stays usable
    else:
        assert window.scope.load_analysis(analysis)
        assert window.project.open_project(root)
    assert window.tree.wait_loaded()
    assert window.tree.analysis.text() == analysis
    assert text_for("gui.tree.no_functions") not in window.tree.message.text()

    window.tree.view.setCurrentIndex(_rows(window, "add")[0])
    window.tree.edit_button.click()
    assert window.tabs.currentWidget() is window.editor and window.editor.session is not None
    titles = [column.title for column in window.editor.session.columns]
    assert titles[:2] == ["a (int)", "b (int)"], titles


def test_the_last_analysis_chosen_wins_and_a_failed_load_changes_nothing(
    app_instance: QApplication, tmp_path: Path
) -> None:
    root, analysis = _project(tmp_path)
    window = MainWindow()
    assert window.project.open_project(root)
    assert window.scope.load_analysis(analysis)
    window.tree.analysis.setText("typed.json")
    assert not window.scope.load_analysis(str(tmp_path / "missing.json"))
    assert window.tree.analysis.text() == "typed.json"
    assert window.scope.load_analysis(analysis)
    assert window.tree.analysis.text() == analysis and window.tree.wait_loaded()


def test_another_project_does_not_get_the_analysis_of_the_one_before(
    app_instance: QApplication, tmp_path: Path
) -> None:
    (tmp_path / "one").mkdir()
    (tmp_path / "two").mkdir()
    (root, analysis), (other, _) = _project(tmp_path / "one"), _project(tmp_path / "two")
    window = MainWindow()
    assert window.project.open_project(root)
    assert window.scope.load_analysis(analysis) and window.tree.wait_loaded()
    assert window.project.open_project(other) and window.tree.wait_loaded()
    assert window.tree.analysis.text() == "" and not _rows(window, "add")
    assert window.scope.units.count() == 0 and not window.scope.session.analysis


def test_an_analysis_loaded_during_a_run_waits_for_its_end(
    app_instance: QApplication, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _root, analysis = _project(tmp_path)
    window = MainWindow()
    loads: list[int] = []
    monkeypatch.setattr(window.tree, "load_async", lambda *_: loads.append(1))
    monkeypatch.setattr(type(window.tree), "running", property(lambda _self: True))
    assert window.scope.load_analysis(analysis)
    assert window.tree.analysis.text() == analysis and not loads

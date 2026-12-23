"""The Test cases tab driven without a display. verifies: TOOL-UIX-150."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QModelIndex, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLineEdit, QMessageBox

from ectt.gui.window import MainWindow
from ectt.tcm.datacases import TestCasesFile, load_test_cases_file, save_test_cases_file
from tests.rep.test_tree import _case, _project

FILE = "tests/calc.tests"
Buttons = QMessageBox.StandardButton


@pytest.fixture(scope="module")
def app() -> QApplication:
    return QApplication.instance() or QApplication(sys.argv[:1])  # type: ignore[return-value]


def answer(monkeypatch: pytest.MonkeyPatch, button: QMessageBox.StandardButton) -> list[str]:
    asked: list[str] = []

    def question(_parent: object, _title: str, text: str, *_more: object) -> QMessageBox.StandardButton:
        asked.append(text)
        return button

    monkeypatch.setattr(QMessageBox, "question", question)
    return asked


def node_named(window: MainWindow, name: str) -> QModelIndex:
    flags = Qt.MatchFlag.MatchExactly | Qt.MatchFlag.MatchRecursive
    return window.tree.model.findItems(name, flags)[0].index()


def opened(tmp_path: Path, select: str = "c.1") -> MainWindow:
    if not (tmp_path / "ectt.project").exists():
        _project(tmp_path, [_case("c.1", "add")])
    window = MainWindow()
    assert window.project.open_project(str(tmp_path)) and window.tree.load()
    window.tree.view.setCurrentIndex(node_named(window, select))
    assert window.tree.edit_button.isEnabled()
    window.tree.edit_button.click()
    assert window.tabs.currentWidget() is window.editor
    return window


def cell(window: MainWindow, case_id: str, title: str):  # type: ignore[no-untyped-def]
    table = window.editor.table
    column = next(i for i in range(table.columnCount()) if table.horizontalHeaderItem(i).text() == title)
    row = next(i for i in range(table.rowCount()) if table.item(i, 0).text() == case_id)
    return table.item(row, column)


def values(tmp_path: Path) -> dict[str, str]:
    return {c.case_id: c.inputs.parameters.get("a", "") for c in load_test_cases_file(tmp_path / FILE).cases}


def test_a_case_is_edited_from_the_tree_and_saved(app: QApplication, tmp_path: Path) -> None:
    """verifies: TOOL-UIX-150"""
    window = opened(tmp_path)
    assert window.editor.table.item(window.editor.table.currentRow(), 0).text() == "c.1"
    assert not window.editor.save_button.isEnabled()
    cell(window, "c.1", "a").setText("7")
    window.editor.save_button.click()
    assert values(tmp_path) == {"c.1": "7"} and not window.editor.save_button.isEnabled()
    selected = window.tree.selected()
    assert selected is not None and selected.test_id == "c.1"


def test_add_copy_and_remove(app: QApplication, tmp_path: Path) -> None:
    """verifies: TOOL-UIX-150"""
    window = opened(tmp_path, "add")
    window.editor.add_button.click()
    window.editor.copy_button.click()
    assert window.editor.table.rowCount() == 3
    assert "a" in cell(window, "add.1", "Notes").text()
    window.editor._select("c.1")
    window.editor.remove_button.click()
    window.editor.save_button.click()
    assert set(values(tmp_path)) == {"add.1", "add.2"}


def test_a_value_still_being_typed_is_not_lost_on_close(
    app: QApplication, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """verifies: TOOL-UIX-150"""
    window = opened(tmp_path)
    window.show()
    table = window.editor.table
    table.editItem(cell(window, "c.1", "a"))
    editor = table.findChild(QLineEdit)
    editor.selectAll()
    QTest.keyClicks(editor, "42")
    assert window.editor.save_button.isEnabled()
    asked = answer(monkeypatch, Buttons.Cancel)
    assert not window.close() and asked and window.isVisible()
    assert cell(window, "c.1", "a").text() == "42"
    answer(monkeypatch, Buttons.Discard)
    assert window.close()
    assert values(tmp_path) == {"c.1": "1"}


def test_save_from_the_close_question(
    app: QApplication, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """verifies: TOOL-UIX-150"""
    window = opened(tmp_path)
    cell(window, "c.1", "a").setText("3")
    answer(monkeypatch, Buttons.Save)
    assert window.close() and values(tmp_path) == {"c.1": "3"}


def test_comments_are_dropped_only_after_a_yes(
    app: QApplication, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """verifies: TOOL-UIX-150"""
    _project(tmp_path, [_case("c.1", "add")])
    path = tmp_path / FILE
    path.write_text("# mine\n" + path.read_text(encoding="utf-8"), encoding="utf-8", newline="\n")
    window = opened(tmp_path)
    cell(window, "c.1", "a").setText("2")
    kept = path.read_bytes()
    asked = answer(monkeypatch, Buttons.Cancel)
    window.editor.save_button.click()
    assert "1 comment" in asked[0] and path.read_bytes() == kept and window.editor.save_button.isEnabled()
    answer(monkeypatch, Buttons.Save)
    window.editor.save_button.click()
    assert values(tmp_path) == {"c.1": "2"}


def test_a_refused_save_is_shown_and_nothing_is_lost(app: QApplication, tmp_path: Path) -> None:
    """verifies: TOOL-UIX-150"""
    window = opened(tmp_path)
    cell(window, "c.1", "a").setText("7")
    save_test_cases_file(TestCasesFile(1, (_case("c.1", "add", a="8"),)), tmp_path / FILE)
    window.editor.save_button.click()
    assert "changed" in window.editor.message.text() and cell(window, "c.1", "a").text() == "7"
    assert values(tmp_path) == {"c.1": "8"}


def test_reloading_the_tree_and_opening_again_keep_unsaved_edits(
    app: QApplication, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """verifies: TOOL-UIX-150"""
    window = opened(tmp_path)
    cell(window, "c.1", "a").setText("7")
    asked = answer(monkeypatch, Buttons.Cancel)
    assert window.tree.load()
    window.tree.view.setCurrentIndex(node_named(window, "add"))
    window.tree.edit_button.click()
    assert not asked and cell(window, "c.1", "a").text() == "7"


def test_only_functions_and_generated_cases_can_be_edited(app: QApplication, tmp_path: Path) -> None:
    """verifies: TOOL-UIX-150"""
    window = opened(tmp_path)
    window.tree.view.setCurrentIndex(node_named(window, "src/calc.c"))
    assert not window.tree.edit_button.isEnabled()

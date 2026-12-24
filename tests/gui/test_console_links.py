# implements: TOOL-UIX-360, TOOL-UIX-090
"""A console line that names a file and a line opens the source there, by mouse or keyboard."""

from __future__ import annotations

from pathlib import Path

import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QKeyEvent, QMouseEvent, QTextCursor
from PySide6.QtWidgets import QApplication, QPlainTextEdit

from ectt.gui import consolelinks
from ectt.gui.window import MainWindow


def test_the_location_in_a_line_is_found_even_with_a_drive_and_a_space() -> None:
    found = consolelinks.location(r"C:\a b\x.c:12:5: error: expected ';'")
    assert found is not None and (found.file, found.line, found.column) == (r"C:\a b\x.c", 12, 5)
    assert consolelinks.location("[done]") is None


def _pane(app: QApplication, text: str) -> tuple[QPlainTextEdit, list[tuple[str, int, int]]]:
    edit = QPlainTextEdit()
    edit.setReadOnly(True)
    edit.setPlainText(text)
    opened: list[tuple[str, int, int]] = []
    consolelinks.attach(edit, lambda found: opened.append((found.file, found.line, found.column)))
    edit.resize(600, 200)
    return edit, opened


def test_enter_and_double_click_open_the_line(app_instance: QApplication) -> None:
    edit, opened = _pane(app_instance, "hello\nsrc/a.c:3:1: warning: unused")
    edit.moveCursor(QTextCursor.MoveOperation.End)
    app_instance.sendEvent(edit, QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Return, Qt.KeyboardModifier.NoModifier))
    where = edit.cursorRect().center().toPointF()
    app_instance.sendEvent(
        edit.viewport(),
        QMouseEvent(QEvent.Type.MouseButtonDblClick, where, edit.viewport().mapToGlobal(where),
                    Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier),
    )
    assert opened == [("src/a.c", 3, 1)] * 2
    assert edit.textInteractionFlags() & Qt.TextInteractionFlag.TextSelectableByKeyboard


@pytest.mark.parametrize("console", ["tree", "operations", "build"])
def test_each_console_of_the_window_opens_the_source(app_instance: QApplication, tmp_path: Path, console: str) -> None:
    (tmp_path / "a b").mkdir()
    source = tmp_path / "a b" / "x.c"
    source.write_text("int a;\nint b;\n", encoding="utf-8")
    window = MainWindow()
    edit, view = {
        "tree": (window.tree.console, window.tree.details),
        "operations": (window.console, window.results.source),
        "build": (window.build.output, window.build.source),
    }[console]
    edit.setPlainText(f"{source}:2:1: error: no")
    app_instance.sendEvent(edit, QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Return, Qt.KeyboardModifier.NoModifier))
    assert view.path == str(source) and view.line == 2
    edit.setPlainText(f"{tmp_path / 'gone.c'}:2:1: error: no")
    app_instance.sendEvent(edit, QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Return, Qt.KeyboardModifier.NoModifier))
    assert "gone.c" in view.toPlainText()
    window.close()

# implements: TOOL-UIX-360, TOOL-UIX-090
"""Console lines that name ``file:line:col`` open the source: double-click, or Enter on the line."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtGui import (
    QKeyEvent,
    QMouseEvent,
    QSyntaxHighlighter,
    QTextCharFormat,
    QTextDocument,
)
from PySide6.QtWidgets import QPlainTextEdit

from ectt.bld.diagnostics import BuildDiagnostic, parse_build_diagnostics

__all__ = ["attach", "location"]


def location(line: str) -> BuildDiagnostic | None:
    """The place ``line`` names, if it names a file and a line."""
    found = parse_build_diagnostics([line])
    return found[0] if found and found[0].file and found[0].line else None


class _Underline(QSyntaxHighlighter):
    def __init__(self, document: QTextDocument) -> None:
        super().__init__(document)

    def highlightBlock(self, text: str) -> None:
        if (found := location(text)) and (start := text.find(found.file)) >= 0:
            link = QTextCharFormat()
            link.setFontUnderline(True)
            self.setFormat(start, len(found.file) + 1 + len(str(found.line)), link)


class _Links(QObject):
    def __init__(self, edit: QPlainTextEdit, show: Callable[[BuildDiagnostic], object]) -> None:
        super().__init__(edit)
        self._edit, self._show = edit, show

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if isinstance(event, QKeyEvent) and event.type() == QEvent.Type.KeyPress:
            if event.key() not in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                return False
            cursor = self._edit.textCursor()
        elif isinstance(event, QMouseEvent) and event.type() == QEvent.Type.MouseButtonDblClick:
            cursor = self._edit.cursorForPosition(event.position().toPoint())
        else:
            return False
        found = location(cursor.block().text())
        if found is None:
            return False
        self._show(found)
        return True


def attach(edit: QPlainTextEdit, show: Callable[[BuildDiagnostic], object]) -> None:
    """Call ``show`` with the place a chosen line of ``edit`` names."""
    edit.setTextInteractionFlags(
        edit.textInteractionFlags()
        | Qt.TextInteractionFlag.TextSelectableByMouse
        | Qt.TextInteractionFlag.TextSelectableByKeyboard
    )
    links = _Links(edit, show)
    edit.installEventFilter(links)
    edit.viewport().installEventFilter(links)
    _Underline(edit.document())

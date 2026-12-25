# implements: TOOL-UIX-090, TOOL-UIX-220
"""A read-only source view: line numbers, syntax colours and one marked line.

``setPlainText`` and ``clear`` stay usable and count as a message: no numbers, no colours, no mark.
"""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import QEvent, QRect, QSize, Qt
from PySide6.QtGui import (
    QColor,
    QFontMetricsF,
    QPainter,
    QPaintEvent,
    QResizeEvent,
    QShowEvent,
    QSyntaxHighlighter,
    QTextCharFormat,
    QTextCursor,
    QTextDocument,
    QTextFormat,
)
from PySide6.QtWidgets import QPlainTextEdit, QTextEdit, QWidget

from ectt.core.text import message as text_for
from ectt.gui import motion, theme

__all__ = ["LIMIT", "SourceView"]

#: Above this many characters a file is shown without colours, so that opening it stays quick.
LIMIT = 200_000
_TAB = 4
_C_SUFFIXES = (".c", ".h")
_YAML_SUFFIXES = (".tests", ".yaml", ".yml", ".project")

#: Per line number (from 0): (start, length, palette field), both in UTF-16 units as QTextDocument counts.
_Ranges = dict[int, list[tuple[int, int, str]]]


def _units(text: str) -> int:
    return len(text.encode("utf-16-le", "surrogatepass")) // 2


def _colour_ranges(code: str, path: str) -> _Ranges:
    name = path.lower()
    if len(code) > LIMIT or not name.endswith(_C_SUFFIXES + _YAML_SUFFIXES):
        return {}
    try:
        from pygments.lexers.c_cpp import CLexer
        from pygments.lexers.data import YamlLexer
        from pygments.token import Comment, Keyword, Name, Number, String
    except ImportError:
        return {}
    # Order matters: the preprocessor tokens are kinds of comment.
    roles = (
        (Comment.Preproc, "stale"), (Comment.PreprocFile, "stale"), (Comment, "muted"), (String, "pass_"),
        (Number, "timeout"), (Keyword, "accent"), (Name.Tag, "accent"), (Name.Function, "info"),
    )
    lexer = CLexer() if name.endswith(_C_SUFFIXES) else YamlLexer()
    ranges: _Ranges = {}
    line = column = 0
    # Unprocessed: get_tokens() strips and adds newlines and drops a BOM, which would shift the offsets.
    for _at, kind, value in lexer.get_tokens_unprocessed(code if code.endswith("\n") else code + "\n"):
        role = next((field for token, field in roles if kind in token), "")
        for index, part in enumerate(value.split("\n")):
            if index:
                line, column = line + 1, 0
            length = _units(part)
            if role and length:
                ranges.setdefault(line, []).append((column, length, role))
            column += length
    return ranges


class _Highlighter(QSyntaxHighlighter):
    def __init__(self, document: QTextDocument) -> None:
        super().__init__(document)
        self.ranges: _Ranges = {}

    def highlightBlock(self, text: str) -> None:
        for start, length, role in self.ranges.get(self.currentBlock().blockNumber(), ()):
            style = QTextCharFormat()
            style.setForeground(QColor(getattr(theme.current(), role)))
            self.setFormat(start, length, style)


class _Gutter(QWidget):
    def __init__(self, view: SourceView) -> None:
        super().__init__(view)
        self._view = view

    def sizeHint(self) -> QSize:
        return QSize(self._view.gutter_width(), 0)

    def paintEvent(self, event: QPaintEvent) -> None:
        self._view.paint_gutter(self, event.rect())


class SourceView(QPlainTextEdit):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.path = ""
        self.line = 0
        self._text = ""
        self._centre_on_show = False
        self.setReadOnly(True)
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.setFont(theme.mono_font())
        self.setAccessibleName(text_for("gui.build.source"))
        self._highlighter = _Highlighter(self.document())
        self._gutter = _Gutter(self)
        self._gutter.hide()
        self.updateRequest.connect(self._follow_scroll)
        self.blockCountChanged.connect(lambda _count: self._fit_gutter())
        self._fit_tabs()

    def show_source(self, text: str, path: str, line: int = 0, column: int = 0) -> None:
        """Show ``text`` as the file ``path`` with ``line`` (from 1) marked and in the middle of the view."""
        text = text.replace("\r\n", "\n").replace("\r", "\n")
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        same_path = bool(path) and path == self.path
        bar = self.verticalScrollBar()
        motion.animate(bar, b"value", bar.value(), 0)  # a movement still running was meant for the last call
        before = bar.value()
        if not (same_path and text == self._text):
            self._highlighter.ranges = _colour_ranges(text, path)
            super().setPlainText(text)
        self.path, self._text = path, text
        block = self.document().findBlockByNumber(line - 1) if line > 0 else None
        self.line = line if block is not None and block.isValid() else 0
        self._gutter.show()
        self._fit_gutter()
        if self.line and block is not None:
            cursor = QTextCursor(block)
            offset = _units(block.text()[: max(column - 1, 0)])
            cursor.setPosition(block.position() + min(offset, block.length() - 1))
            self.setTextCursor(cursor)
        self._mark()
        if same_path:
            bar.setValue(before)  # setting the text or the cursor moved it: start the movement from where it was
        self._centre(motion_ms=theme.MOTION["normal"] if same_path and self.isVisible() else 0)
        self._centre_on_show = not self.isVisible()
        self._gutter.update()

    def show_message(self, text: str) -> None:
        """Show ``text`` as it is: not a file, so no numbers, colours or mark."""
        self.setPlainText(text)
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)

    def recolour(self, text: str) -> None:
        """Colour ``text``, which the view now holds after an edit."""
        if text != self._text:  # colouring is itself reported as a change of text
            self._text = text
            self._highlighter.ranges = _colour_ranges(text, self.path or "new.c")
            self._highlighter.rehighlight()

    def setPlainText(self, text: str) -> None:
        self._forget()
        super().setPlainText(text)

    def clear(self) -> None:
        self._forget()
        super().clear()

    def _forget(self) -> None:
        self.path, self.line, self._text = "", 0, ""
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self._centre_on_show = False
        self._highlighter.ranges = {}
        motion.animate(self.verticalScrollBar(), b"value", 0, 0)  # stops a movement meant for the old text
        self.setExtraSelections([])
        self._gutter.hide()
        self.setViewportMargins(0, 0, 0, 0)

    def _mark(self) -> None:
        if not self.line:
            self.setExtraSelections([])
            return
        selection = QTextEdit.ExtraSelection()
        selection.format.setBackground(QColor(theme.current().line_mark))
        selection.format.setProperty(QTextFormat.Property.FullWidthSelection, True)
        selection.cursor = QTextCursor(self.document().findBlockByNumber(self.line - 1))
        self.setExtraSelections([selection])

    def _centre(self, motion_ms: int) -> None:
        if not self.line:
            return
        bar = self.verticalScrollBar()
        shown = self._rows(self.viewport().height())
        target = max(bar.minimum(), min(self.line - 1 - shown // 2, bar.maximum()))
        motion.animate(bar, b"value", target, motion_ms)

    def _rows(self, height: int) -> int:
        """How many whole lines fit in ``height``."""
        line = self.blockBoundingRect(self.firstVisibleBlock()).height()
        return int(height / line) if line else 0

    def gutter_width(self) -> int:
        digits = len(str(max(self.blockCount(), 1)))
        return self.fontMetrics().horizontalAdvance("9" * max(digits, 3)) + theme.SPACE_2 * 2

    def paint_gutter(self, gutter: QWidget, area: QRect) -> None:
        palette = theme.current()
        painter = QPainter(gutter)
        painter.fillRect(area, QColor(palette.surface_alt))
        painter.setFont(self.font())
        block = self.firstVisibleBlock()
        top = self.blockBoundingGeometry(block).translated(self.contentOffset()).top()
        while block.isValid() and top <= area.bottom():
            height = self.blockBoundingRect(block).height()
            number = block.blockNumber() + 1
            painter.setPen(QColor(palette.text if number == self.line else palette.muted))
            painter.drawText(
                0, int(top), gutter.width() - theme.SPACE_2, int(height), Qt.AlignmentFlag.AlignRight, str(number)
            )
            top += height
            block = block.next()

    def _fit_gutter(self) -> None:
        if self._gutter.isHidden():
            return
        self.setViewportMargins(self.gutter_width(), 0, 0, 0)
        self._place_gutter()

    def _place_gutter(self) -> None:
        # From the viewport: the stylesheet's border and padding put it inside the frame.
        area = self.viewport().geometry()
        width = self.gutter_width()
        self._gutter.setGeometry(area.x() - width, area.y(), width, area.height())

    def _follow_scroll(self, _area: QRect, _dy: int) -> None:
        if not self._gutter.isHidden():
            self._place_gutter()
            self._gutter.update()

    def _fit_tabs(self) -> None:
        self.setTabStopDistance(_TAB * QFontMetricsF(self.font()).horizontalAdvance(" "))

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._fit_gutter()
        below = self.line - 1 - self.firstVisibleBlock().blockNumber()
        now = self.viewport().height()
        before = now + event.oldSize().height() - event.size().height()
        if self.line and self._rows(now) <= below < self._rows(before):
            self._centre(motion_ms=0)  # the marked line was in view and the smaller pane would hide it

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        self._fit_gutter()
        if self._centre_on_show:  # the height was not known while hidden
            self._centre_on_show = False
            self._centre(motion_ms=0)

    def changeEvent(self, event: Any) -> None:
        super().changeEvent(event)
        if not hasattr(self, "_gutter"):
            return  # Qt sends events while the view is still being built
        if event.type() == QEvent.Type.PaletteChange:
            self._highlighter.rehighlight()
            if self.line:
                self._mark()
            self._gutter.update()
        elif event.type() == QEvent.Type.FontChange:
            self._fit_tabs()
            self._fit_gutter()

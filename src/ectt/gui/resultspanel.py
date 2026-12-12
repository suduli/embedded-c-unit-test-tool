"""The Results tab: each test's outcome, what failed, and the source where it failed (TOOL-UIX-220)."""

from __future__ import annotations

from dataclasses import replace

from PySide6.QtCore import Qt
from PySide6.QtGui import QTextCursor, QTextFormat
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QHeaderView,
    QLabel,
    QPlainTextEdit,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from ectt.bld.diagnostics import BuildDiagnostic
from ectt.core.text import message as text_for
from ectt.gui.build import source_excerpt
from ectt.gui.results import ResultRow, result_rows
from ectt.gui.treemodel import Tree

__all__ = ["ResultsPanel", "show_source"]

_COLUMNS = ("test", "environment", "unit", "outcome", "assertion", "expected", "actual", "location")


def show_source(view: QPlainTextEdit, root: str, path: str, line: int) -> str:
    """Put the file in ``view`` with ``line`` highlighted; the reason when it cannot be shown."""
    view.setExtraSelections([])
    text, problem = source_excerpt(root, BuildDiagnostic(path, line, 0, "note", ""))
    if problem:
        reason = text_for(f"gui.build.{problem}", file=path)
        view.setPlainText(reason)
        return reason
    view.setPlainText(text)
    block = view.document().findBlockByLineNumber(max(line - 1, 0))
    if line and block.isValid():
        cursor = QTextCursor(block)
        view.setTextCursor(cursor)
        selection = QTextEdit.ExtraSelection()
        selection.format.setBackground(view.palette().alternateBase())
        selection.format.setProperty(QTextFormat.Property.FullWidthSelection, True)
        selection.cursor = cursor
        view.setExtraSelections([selection])
        view.centerCursor()
    return ""


class ResultsPanel(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self._tree: Tree | None = None
        self.rows: list[ResultRow] = []
        self.failures_only = QCheckBox(text_for("gui.results.failures_only"))
        self.summary = QLabel(text_for("gui.results.none"))
        self.table = QTableWidget(0, len(_COLUMNS))
        self.table.setHorizontalHeaderLabels([text_for(f"gui.results.column.{c}") for c in _COLUMNS])
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setAccessibleName(text_for("gui.results.label"))
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.table.verticalHeader().setVisible(False)
        self.source = QPlainTextEdit()
        self.source.setReadOnly(True)
        self.source.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.source.setAccessibleName(text_for("gui.build.source"))
        split = QSplitter(Qt.Orientation.Vertical)
        split.addWidget(self.table)
        split.addWidget(self.source)
        layout = QVBoxLayout(self)
        layout.addWidget(self.failures_only)
        layout.addWidget(self.summary)
        layout.addWidget(split, 1)
        self.failures_only.toggled.connect(self._fill)
        self.table.currentCellChanged.connect(lambda row, *_rest: self.open_row(row))

    def show_tree(self, tree: Tree | None) -> None:
        self._tree = tree
        self._fill()

    def _fill(self) -> None:
        shown = self.table.currentRow()
        keep = self.rows[shown] if 0 <= shown < len(self.rows) else None
        self.rows = [] if self._tree is None else result_rows(
            self._tree.node, failures_only=self.failures_only.isChecked()
        )
        self.table.blockSignals(True)
        self.table.setRowCount(0)  # also drops the current cell
        self.table.setRowCount(len(self.rows))
        for number, row in enumerate(self.rows):
            stale = f" ({text_for('gui.tree.stale')})" if row.stale else ""
            location = f"{row.file}:{row.line}" if row.file and row.line else (row.file or row.reported)
            cells = (row.test, row.environment, row.unit, row.outcome + stale, row.assertion, row.expected,
                     row.actual, location)
            for column, value in enumerate(cells):
                self.table.setItem(number, column, QTableWidgetItem(value))
        self.table.resizeColumnsToContents()
        self.table.blockSignals(False)
        if self._tree is None:
            self.summary.setText(text_for("gui.results.none"))
        else:
            counts = self._tree.node.counts
            self.summary.setText(text_for("gui.results.summary", passed=counts["pass"], **counts))
        # An edit above the test moves its line without making it another row.
        same = [keep] if keep in self.rows else [r for r in self.rows if keep and replace(r, line=keep.line) == keep]
        if same:
            self.table.setCurrentCell(self.rows.index(same[0]), 0)
        else:
            self.source.clear()

    def open_row(self, row: int) -> bool:
        """Show where the failure of ``row`` is; False when there is no file to open."""
        if self._tree is None or not 0 <= row < len(self.rows):
            return False
        picked = self.rows[row]
        if not picked.file:
            self.source.setExtraSelections([])
            self.source.setPlainText(text_for("gui.results.no_file", reported=picked.reported or "-"))
            return False
        return not show_source(self.source, self._tree.root, picked.file, picked.line)

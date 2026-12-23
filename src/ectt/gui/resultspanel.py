"""The Results tab: each test's outcome, what failed, and the source where it failed (TOOL-UIX-220)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ectt.bld.diagnostics import BuildDiagnostic
from ectt.core.text import message as text_for
from ectt.gui import theme
from ectt.gui.build import source_excerpt
from ectt.gui.results import ResultRow, result_rows
from ectt.gui.runview import ElidedLabel
from ectt.gui.sourceview import SourceView
from ectt.gui.treemodel import Tree

__all__ = ["FAILED", "ResultsPanel", "show_source"]

FAILED = ("fail", "error", "timeout")
_COLUMNS = ("test", "environment", "unit", "outcome", "assertion", "expected", "actual", "location")


def show_source(view: SourceView, root: str, path: str, line: int) -> str:
    """Put the file in ``view`` with ``line`` highlighted; the reason when it cannot be shown."""
    text, problem = source_excerpt(root, BuildDiagnostic(path, line, 0, "note", ""))
    if problem:
        reason = text_for(f"gui.build.{problem}", file=path)
        view.show_message(reason)
        return reason
    view.show_source(text, path, line)
    return ""


class ResultsPanel(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self._tree: Tree | None = None
        self.rows: list[ResultRow] = []
        self.failures_only = QCheckBox(text_for("gui.results.failures_only"))
        self.summary = QLabel(text_for("gui.results.none"))
        self.table = QTableWidget(0, len(_COLUMNS))
        self.table.setTabKeyNavigation(False)  # Tab goes on to the next control; the arrow keys move in the table
        self.table.setHorizontalHeaderLabels([text_for(f"gui.results.column.{c}") for c in _COLUMNS])
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setAccessibleName(text_for("gui.results.label"))
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.table.verticalHeader().setVisible(False)
        # The outcome comes first on screen: a narrow panel shows the first columns only.
        self.table.horizontalHeader().moveSection(_COLUMNS.index("outcome"), 0)
        self.source = SourceView()
        self.source.setAccessibleName(text_for("gui.build.source"))
        self.source.show_message(text_for("gui.source.none"))
        #: What the chosen failure is about: where it is, and the expected and the actual value side by side.
        self.where, self.expected, self.actual = ElidedLabel(), QLabel(), QLabel()
        self.header = theme.mark(QFrame(), card=True)
        strip = QHBoxLayout(self.header)
        for label in (self.where, self.expected, self.actual):
            label.setTextFormat(Qt.TextFormat.PlainText)
            label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            theme.mark(label, mono=True)
            strip.addWidget(label, 1 if label is self.where else 0)
        theme.mark(self.expected, tone="pass")
        theme.mark(self.actual, tone="fail")
        self.header.hide()
        shown = QWidget()
        shown.setProperty("own_spacing", True)
        right = QVBoxLayout(shown)
        right.setContentsMargins(0, 0, 0, 0)
        right.setSpacing(theme.SPACE_2)
        right.addWidget(self.header)
        right.addWidget(self.source, 1)
        split = QSplitter(Qt.Orientation.Horizontal)
        split.addWidget(self.table)
        split.addWidget(shown)
        split.setStretchFactor(0, 1)
        split.setStretchFactor(1, 1)
        layout = QVBoxLayout(self)
        top = QHBoxLayout()
        top.addWidget(self.summary, 1)
        top.addWidget(self.failures_only)
        layout.addLayout(top)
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
            colour = theme.outcome_colour(row.outcome)
            for column, value in enumerate(cells):
                item = QTableWidgetItem(value)
                if colour and _COLUMNS[column] == "outcome":
                    item.setForeground(QColor(colour))
                self.table.setItem(number, column, item)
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
            self.header.hide()
            self.source.show_message(text_for("gui.source.none"))

    def changeEvent(self, event: QEvent) -> None:
        super().changeEvent(event)
        if event.type() == QEvent.Type.PaletteChange and self._tree is not None:
            self._fill()

    def select_test(self, environment: str, unit: str, test: str) -> bool:
        """Choose a test's first row and show its source; False when the loaded tree does not hold it."""
        return self._choose(
            lambda row: (row.environment, row.unit, row.test) == (environment, unit, test)
        )

    def select_first_failure(self) -> bool:
        return self._choose(lambda row: row.outcome in FAILED)

    def _choose(self, wanted: Callable[[ResultRow], bool]) -> bool:
        number = next((i for i, row in enumerate(self.rows) if wanted(row)), -1)
        if number < 0:
            return False
        self.table.setCurrentCell(number, 0)
        self.table.scrollTo(self.table.currentIndex())
        return True

    def _describe(self, row: ResultRow) -> None:
        """The strip above the source. Values keep the blanks shown as ``_`` that the engine reports."""
        at = text_for("gui.source.position", file=row.file, line=row.line) if row.file and row.line else row.file
        self.where.setText(at or row.reported)
        valued = bool(row.expected or row.actual)
        self.expected.setText(f"{text_for('gui.results.expected')} {row.expected}" if valued else "")
        spoken = text_for(f"gui.outcome.{row.outcome}") if row.outcome in FAILED else ""
        self.actual.setText(f"{text_for('gui.results.actual')} {row.actual}" if valued else spoken)
        for label in (self.where, self.expected, self.actual):
            label.setToolTip(label.text())
        for label in (self.expected, self.actual):  # a long value is cut, and does not widen the window
            label.setMinimumWidth(min(label.sizeHint().width(), 3 * theme.TARGET))
        self.header.setVisible(bool(self.where.text() or self.expected.text() or self.actual.text()))

    def open_row(self, row: int) -> bool:
        """Show where the failure of ``row`` is; False when there is no file to open."""
        if self._tree is None or not 0 <= row < len(self.rows):
            return False
        picked = self.rows[row]
        self._describe(picked)
        if not picked.file:
            self.source.show_message(text_for("gui.results.no_file", reported=picked.reported or "-"))
            return False
        return not show_source(self.source, self._tree.root, picked.file, picked.line)

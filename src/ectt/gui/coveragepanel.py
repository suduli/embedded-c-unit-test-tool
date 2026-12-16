# implements: TOOL-UIX-250, TOOL-UIX-280
"""The Coverage tab: a unit's lines with their status, and an HTML report opened in the browser.

Needs PySide6 (the optional ``gui`` extra). What the lines say comes from ``coverage-annotate``
through ``ectt.gui.coverage``, which has no Qt.
"""

from __future__ import annotations

import os

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ectt.core.text import message as text_for
from ectt.gui.coverage import Annotation, annotate, unit_choices
from ectt.gui.treemodel import Tree

__all__ = ["CoveragePanel"]


class CoveragePanel(QWidget):
    """Choose an environment and a unit of the loaded tree; read its lines; open a report."""

    def __init__(self) -> None:
        super().__init__()
        self._tree: Tree | None = None
        self.environment = QComboBox()
        self.environment.setAccessibleName(text_for("gui.coverage.environment"))
        self.unit = QComboBox()
        self.unit.setAccessibleName(text_for("gui.coverage.unit"))
        self.summary = QLabel(text_for("gui.coverage.none"))
        self.summary.setWordWrap(True)
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(
            [text_for("gui.coverage.column.line"), text_for("gui.coverage.column.count"),
             text_for("gui.coverage.column.status")]
        )
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setAccessibleName(text_for("gui.tab.coverage"))
        self.report = QPushButton(text_for("gui.coverage.open_report"))
        self.message = QLabel()
        self.message.setWordWrap(True)

        layout = QVBoxLayout(self)
        layout.addWidget(self.environment)
        layout.addWidget(self.unit)
        layout.addWidget(self.summary)
        layout.addWidget(self.table, 1)
        layout.addWidget(self.report)
        layout.addWidget(self.message)

        self.environment.currentTextChanged.connect(self._fill_units)
        self.unit.currentTextChanged.connect(lambda _unit: self._show())
        self.report.clicked.connect(self._open_report)

    def show_tree(self, tree: Tree | None) -> None:
        """Offer the environments and units of a freshly loaded tree."""
        self._tree = tree
        choices = unit_choices(tree.node) if tree is not None else {}
        self.environment.blockSignals(True)
        self.environment.clear()
        self.environment.addItems(list(choices))
        self.environment.blockSignals(False)
        self._fill_units(self.environment.currentText(), choices)

    def _fill_units(self, environment: str, choices: dict[str, list[str]] | None = None) -> None:
        if choices is None:
            choices = unit_choices(self._tree.node) if self._tree is not None else {}
        self.unit.blockSignals(True)
        self.unit.clear()
        self.unit.addItems(choices.get(environment, []))
        self.unit.blockSignals(False)
        self._show()

    def _show(self) -> None:
        if self._tree is None or not self.environment.currentText() or not self.unit.currentText():
            self.show_annotation(None)
            return
        self.show_annotation(annotate(self._tree.root, self.environment.currentText(), self.unit.currentText()))

    def show_annotation(self, annotation: Annotation | None) -> None:
        """Show one unit's answer; ``None`` clears the view."""
        self.table.setRowCount(0)
        if annotation is None:
            self.summary.setText(text_for("gui.coverage.none"))
            return
        if annotation.error:
            self.summary.setText(annotation.error)
            return
        if not annotation.measured:
            self.summary.setText(text_for(f"gui.coverage.reason.{annotation.reason}"))
            return
        summary = text_for("gui.coverage.summary", covered=annotation.covered, total=len(annotation.rows))
        if annotation.stale:
            summary += " " + text_for("gui.coverage.stale_note")
        self.summary.setText(summary)
        self.table.setRowCount(len(annotation.rows))
        for row, (line, count, status) in enumerate(annotation.rows):
            # The status is written as a word as well as the row's place, so no state is shown by colour alone.
            for column, value in enumerate((str(line), str(count), text_for(f"gui.coverage.status.{status}"))):
                self.table.setItem(row, column, QTableWidgetItem(value))

    def _open_report(self) -> None:
        path, _filter = QFileDialog.getOpenFileName(
            self, text_for("gui.coverage.choose_report"), "", text_for("gui.coverage.report_filter")
        )
        if not path:
            return
        if not os.path.isfile(path):
            self.message.setText(text_for("gui.coverage.report_missing", path=path))
            return
        if QDesktopServices.openUrl(QUrl.fromLocalFile(path)):
            self.message.setText(text_for("gui.coverage.report_opened", path=path))
        else:
            self.message.setText(text_for("gui.coverage.report_failed", path=path))

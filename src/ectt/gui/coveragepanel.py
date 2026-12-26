# implements: TOOL-UIX-250, TOOL-UIX-280
"""The Coverage tab: a unit's lines with their status, and an HTML report opened in the browser.

Needs PySide6 (the optional ``gui`` extra). What the lines say comes from ``coverage-annotate``
through ``ectt.gui.coverage``, which has no Qt.
"""

from __future__ import annotations

import os

from PySide6.QtCore import QEvent, Qt, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QPushButton,
    QScrollArea,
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
from ectt.gui.coverage import Annotation, annotate, unit_choices
from ectt.gui.coveragebars import CoverageBars
from ectt.gui.feedback import MessageLabel
from ectt.gui.justification import JustifyDialog, justify_argv
from ectt.gui.mcdcdetail import McdcDetail
from ectt.gui.treemodel import Tree

__all__ = ["CoveragePanel"]


#: The palette field that colours each line status; the status is also written as a word.
_TONE = {"covered": "pass_", "partial": "timeout", "uncovered": "fail", "justified": "info"}


class CoveragePanel(QWidget):
    """Choose an environment and a unit of the loaded tree; read its lines; make or open a report."""

    #: The chosen unit, or what is known of it, changed.
    unit_changed = Signal()

    def __init__(self) -> None:
        super().__init__()
        self._tree: Tree | None = None
        self._annotation: Annotation | None = None
        self.bars = CoverageBars()
        self.bars.chosen.connect(self.choose)
        self.environment = QComboBox()
        self.environment.setAccessibleName(text_for("gui.coverage.environment"))
        self.unit = QComboBox()
        self.unit.setAccessibleName(text_for("gui.coverage.unit"))
        self.summary = MessageLabel(text_for("gui.coverage.none"))
        self.table = QTableWidget(0, 4)
        self.table.setTabKeyNavigation(False)  # Tab goes on to the next control; the arrow keys move in the table
        self.table.setHorizontalHeaderLabels(
            [text_for("gui.coverage.column.line"), text_for("gui.coverage.column.count"),
             text_for("gui.coverage.column.status"), text_for("gui.coverage.column.source")]
        )
        self.table.verticalHeader().setVisible(False)
        header = self.table.horizontalHeader()
        header.setStretchLastSection(True)
        header.setResizeContentsPrecision(50)  # rows looked at: a unit can have thousands of lines
        for column in range(3):
            header.setSectionResizeMode(column, QHeaderView.ResizeMode.ResizeToContents)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setAccessibleName(text_for("gui.tab.coverage"))
        self.report = QPushButton(text_for("gui.coverage.open_report"))
        self.conditions = QPushButton(text_for("gui.mcdc.open"))
        self.conditions.setEnabled(False)
        self.detail: McdcDetail | None = None
        self.justify = QPushButton(text_for("gui.justify.open"))
        self.justify.setEnabled(False)
        self.justify_dialog: JustifyDialog | None = None
        self.generate = QPushButton(text_for("gui.action.generate_report"))
        self.generate.setEnabled(False)
        self.why = MessageLabel()  # why no report can be generated
        self.message = MessageLabel()

        overview = QScrollArea()
        overview.setWidget(self.bars)
        overview.setWidgetResizable(True)
        self.bars.moved.connect(overview.ensureWidgetVisible)
        overview.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        lines = QWidget()
        lines.setProperty("own_spacing", True)
        right = QVBoxLayout(lines)
        right.setContentsMargins(0, 0, 0, 0)
        right.setSpacing(theme.SPACE_2)
        choice = QHBoxLayout()
        choice.addWidget(self.environment, 1)
        choice.addWidget(self.unit, 2)
        right.addLayout(choice)
        right.addWidget(self.summary)
        right.addWidget(self.table, 1)
        split = QSplitter(Qt.Orientation.Horizontal)
        split.addWidget(overview)
        split.addWidget(lines)
        split.setStretchFactor(0, 2)
        split.setStretchFactor(1, 3)
        layout = QVBoxLayout(self)
        layout.addWidget(split, 1)
        layout.addWidget(self.why)
        last = QHBoxLayout()
        last.addWidget(self.message, 1)
        last.addWidget(self.justify)
        last.addWidget(self.conditions)
        last.addWidget(self.generate)
        last.addWidget(self.report)
        layout.addLayout(last)

        self.environment.currentTextChanged.connect(self._fill_units)
        self.unit.currentTextChanged.connect(lambda _unit: self._show())
        self.report.clicked.connect(lambda _checked: self.open_report())
        self.conditions.clicked.connect(lambda _checked: self.open_conditions())
        self.justify.clicked.connect(lambda _checked: self.open_justify())
        self.table.itemSelectionChanged.connect(self._allow_justify)

    def show_tree(self, tree: Tree | None) -> None:
        """Offer the environments and units of a freshly loaded tree."""
        self._tree = tree
        units = [n for n in tree.node.walk() if n.kind == "unit"] if tree is not None else []
        self.bars.show_units([(n.environment, n.unit, n.covered, n.total) for n in units])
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

    def open_conditions(self) -> None:
        """Show the condition detail of the chosen unit (TOOL-UIX-260)."""
        if self._tree is None:
            return
        self._close_detail()
        self.detail = McdcDetail(self)
        self.detail.read(self._tree, self.environment.currentText(), self.unit.currentText())
        self.detail.show()

    def _uncovered_line(self) -> int:
        """The selected line when no test ran it and nothing justifies it, else 0."""
        chosen = self.table.selectionModel().selectedRows()
        if self._tree is None or self._annotation is None or not chosen:
            return 0
        line, _count, status = self._annotation.rows[chosen[0].row()]
        return line if status == "uncovered" else 0

    def _allow_justify(self) -> None:
        self.justify.setEnabled(self._uncovered_line() > 0)

    def open_justify(self) -> None:
        """Record why the selected line cannot be covered by test (TOOL-UIX-290)."""
        line = self._uncovered_line()
        if not line or self._tree is None:
            return
        unit = self.unit.currentText()
        argv = justify_argv(self._tree.root, self.environment.currentText(), unit, line)
        dialog = JustifyDialog(argv, text_for("gui.justify.line", unit=unit, line=line), self)
        dialog.accepted.connect(self._show)
        dialog.finished.connect(lambda _result: self._forget_justify())
        self.justify_dialog = dialog
        dialog.show()

    def _forget_justify(self) -> None:
        if self.justify_dialog is not None:
            self.justify_dialog.deleteLater()
            self.justify_dialog = None

    def _close_detail(self) -> None:
        if self.detail is not None:  # it speaks of the unit, or the run, before
            self.detail.reject()
            self.detail.deleteLater()
            self.detail = None

    def stop(self) -> None:
        """End anything still reading, for a window that is closing."""
        self._close_detail()

    def _show(self) -> None:
        if self.justify_dialog is not None:  # it names a line of what was shown before
            self.justify_dialog.reject()
        self._close_detail()
        self._read()
        self.unit_changed.emit()

    def _read(self) -> None:
        if self._tree is None or not self.environment.currentText() or not self.unit.currentText():
            self.show_annotation(None)
            return
        self.show_annotation(annotate(self._tree.root, self.environment.currentText(), self.unit.currentText()))

    def choose(self, environment: str, unit: str) -> None:
        """Show the lines of one unit."""
        self.environment.setCurrentText(environment)
        self.unit.setCurrentText(unit)

    def _source_lines(self) -> list[str]:
        if self._tree is None:
            return []
        text, problem = source_excerpt(self._tree.root, BuildDiagnostic(self.unit.currentText(), 0, 0, "note", ""))
        return [] if problem else text.split("\n")  # as gcov counts: a form feed does not start a line

    def changeEvent(self, event: QEvent) -> None:
        super().changeEvent(event)
        if event.type() == QEvent.Type.PaletteChange and self._annotation is not None:
            self.show_annotation(self._annotation)

    def show_annotation(self, annotation: Annotation | None) -> None:
        """Show one unit's answer; ``None`` clears the view."""
        self._annotation = annotation
        self.conditions.setEnabled(annotation is not None and annotation.measured)
        self.table.setRowCount(0)
        self.justify.setEnabled(False)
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
        justified = sum(status == "justified" for _line, _count, status in annotation.rows)
        if justified:
            summary += " " + text_for("gui.justify.counted", count=justified)
        if annotation.invalidated:
            summary += " " + text_for("gui.justify.stale", count=annotation.invalidated)
        if annotation.unverifiable:
            summary += " " + text_for("gui.justify.unverifiable", count=annotation.unverifiable)
        if annotation.stale:
            summary += " " + text_for("gui.coverage.stale_note")
        self.summary.setText(summary)
        self.table.setRowCount(len(annotation.rows))
        source = self._source_lines()
        palette, code = theme.current(), theme.mono_font()
        for row, (line, count, status) in enumerate(annotation.rows):
            # The status is written as a word as well as the row's place, so no state is shown by colour alone.
            for column, value in enumerate((str(line), str(count), text_for(f"gui.coverage.status.{status}"))):
                item = QTableWidgetItem(value)
                if column == 2 and status in _TONE:
                    item.setForeground(QColor(getattr(palette, _TONE[status])))
                self.table.setItem(row, column, item)
            text = QTableWidgetItem(source[line - 1].expandtabs(4) if 0 < line <= len(source) else "")
            text.setFont(code)
            self.table.setItem(row, 3, text)

    def open_report(self) -> None:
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

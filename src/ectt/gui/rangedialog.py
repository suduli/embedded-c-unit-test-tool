# implements: TOOL-UIX-190
"""Ask for ranges of the integer inputs and say how many cases they make, before they are made."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QHeaderView,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ectt.core.text import message as text_for
from ectt.gui.caseeditor import CaseEditSession, Column
from ectt.gui.feedback import MessageLabel
from ectt.gui.rangeplan import Made, RangeEntry, plan

__all__ = ["RangeDialog", "ranged_columns"]


def ranged_columns(session: CaseEditSession) -> list[Column]:
    """The inputs a range can be given for: integer parameters and globals."""
    return [
        column
        for column in session.columns
        if column.editable
        and column.section in ("parameters", "globals")
        and column.shape is not None
        and column.shape["kind"] in ("int", "bool")
    ]


class RangeDialog(QDialog):
    def __init__(self, parent: QWidget, session: CaseEditSession, case_id: str) -> None:
        super().__init__(parent)
        self.setWindowTitle(text_for("gui.ranges.title"))
        self.columns = ranged_columns(session)
        self.made = Made()

        intro = MessageLabel(text_for("gui.ranges.intro", case=case_id))
        self.table = QTableWidget(len(self.columns), 4)
        self.table.setAccessibleName(text_for("gui.ranges.table"))
        self.table.setHorizontalHeaderLabels([text_for(f"gui.ranges.{n}") for n in ("input", "low", "high", "step_title")])
        self.table.verticalHeader().setVisible(False)
        self.table.setTabKeyNavigation(False)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        for row, column in enumerate(self.columns):
            name = QTableWidgetItem(column.title)
            name.setFlags(Qt.ItemFlag.ItemIsEnabled)
            self.table.setItem(row, 0, name)
            for number, text in ((1, ""), (2, ""), (3, "1")):
                self.table.setItem(row, number, QTableWidgetItem(text))

        def check(name: str) -> QCheckBox:
            box = QCheckBox(text_for(f"gui.ranges.{name}"))
            box.toggled.connect(lambda _on: self._count())
            return box

        self.boundary = check("boundary")
        self.every = check("every")
        self.outside = check("outside")
        self.message = MessageLabel()
        self.message.setAccessibleName(text_for("gui.ranges.count"))

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
        self.make_button = buttons.addButton("", QDialogButtonBox.ButtonRole.AcceptRole)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        for widget in (intro, self.table, self.boundary, self.every, self.outside, self.message, buttons):
            layout.addWidget(widget)
        self.table.itemChanged.connect(lambda _item: self._count())
        self.resize(560, 420)
        self._count()

    def _text(self, row: int, column: int) -> str:
        item = self.table.item(row, column)
        return item.text().strip() if item is not None else ""

    def _count(self) -> None:
        boundary = self.boundary.isChecked()
        self.every.setEnabled(boundary)
        self.outside.setEnabled(boundary)
        self.table.setColumnHidden(3, boundary)
        entries = [
            RangeEntry(column.name, column.shape, self._text(row, 1), self._text(row, 2), self._text(row, 3))
            for row, column in enumerate(self.columns)
            if column.shape is not None and (self._text(row, 1) or self._text(row, 2))
        ]
        self.made = plan(
            entries, boundary=boundary, every_combination=self.every.isChecked(), outside=self.outside.isChecked()
        )
        lines = [self.made.problem]
        if self.made.rows:
            lines = [text_for("gui.ranges.blank_expected" if boundary else "gui.ranges.same_expected")]
            if self.made.left_out:
                lines.append(text_for("gui.ranges.left_out", count=self.made.left_out))
        elif not entries:
            lines = [text_for("gui.ranges.nothing")]
        self.message.setText("\n".join(filter(None, lines)))
        self.make_button.setText(text_for("gui.ranges.make", count=len(self.made.rows)))
        self.make_button.setEnabled(bool(self.made.rows))

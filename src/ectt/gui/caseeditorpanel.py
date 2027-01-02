# implements: TOOL-UIX-150, TOOL-UIX-160, TOOL-UIX-170, TOOL-UIX-190
"""The Test cases tab: one row per case of a function, saved through ``test-case-save``."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from PySide6.QtCore import QModelIndex, QPersistentModelIndex, Qt, Signal
from PySide6.QtGui import QWheelEvent
from PySide6.QtWidgets import (
    QAbstractItemDelegate,
    QAbstractItemView,
    QComboBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ectt.core.text import message as text_for
from ectt.gui.caseeditor import CaseEditSession, Column
from ectt.gui.feedback import MessageLabel
from ectt.gui.rangedialog import RangeDialog, ranged_columns
from ectt.gui.stubview import StubDialog
from ectt.gui.treemodel import Tree
from ectt.gui.valuetree import ValueTree, list_editor
from ectt.tcm.valueshape import COMPOSITE, MOST_ELEMENTS

__all__ = ["CaseEditorPanel"]

_Buttons = QMessageBox.StandardButton
#: What a cell is edited as: a pointer's count, where the text also sums up its elements.
_VALUE = Qt.ItemDataRole.UserRole
# A summary of many elements would push every other column out of sight.
_WIDEST = 400


class _Count(QSpinBox):
    def __init__(self) -> None:
        super().__init__()
        # The style sheet's border leaves the step buttons undrawn; typing and the arrow keys remain.
        self.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)

    def wheelEvent(self, event: QWheelEvent) -> None:
        event.ignore()  # scrolling past must not drop elements

    def focusNextPrevChild(self, forward: bool) -> bool:
        self.interpretText()  # the tree that a new count shows is then the next stop
        return super().focusNextPrevChild(forward)


class _Delegate(QStyledItemDelegate):
    """Typing in a cell enables Save at once, so a click on it takes the value in."""

    typed = Signal()
    #: The editor last opened; only used while the table is editing.
    editor: QWidget
    #: The analysed shape of a column, set by the panel.
    shape_at: Callable[[int], dict[str, Any] | None]

    def createEditor(self, parent: QWidget, option: QStyleOptionViewItem, index: QModelIndex) -> QWidget:  # type: ignore[override]
        listed = list_editor(parent, self.shape_at(index.column()), str(index.data() or ""))
        editor = self.editor = listed or super().createEditor(parent, option, index)
        if isinstance(editor, QComboBox):
            editor.textActivated.connect(lambda _text: self.typed.emit())
        if isinstance(editor, QLineEdit):
            editor.textEdited.connect(lambda _text: self.typed.emit())
        return editor

    def setEditorData(self, editor: QWidget, index: QModelIndex | QPersistentModelIndex) -> None:
        if isinstance(editor, QLineEdit):
            editor.setText(index.data(_VALUE))
        else:
            super().setEditorData(editor, index)


class CaseEditorPanel(QWidget):
    #: Emitted after the file is written.
    saved = Signal()
    #: Emitted when a save is refused, so the reason can be shown.
    save_failed = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.session: CaseEditSession | None = None
        self._other_units: list[str] = []  # of the environment(s) the unit under test is in
        self.heading = MessageLabel()
        self.message = MessageLabel(text_for("gui.cases.none"))
        self.heading.setAccessibleName(text_for("gui.cases.heading"))
        self.message.setAccessibleName(text_for("gui.cases.messages"))
        self.table = QTableWidget()
        self.table.setAccessibleName(text_for("gui.cases.table"))
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectItems)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.verticalHeader().setVisible(False)
        self.table.setTabKeyNavigation(False)  # Tab goes on to the next control; the arrow keys move in the table
        self._delegate = _Delegate(self.table)
        self._delegate.typed.connect(self._typing)
        self._delegate.shape_at = self._shape_at
        self.elements = _Count()
        self.elements.setRange(0, MOST_ELEMENTS)
        self.elements.setAccessibleName(text_for("gui.values.elements"))
        self.elements.setKeyboardTracking(False)  # typing 16 must not pass through 1, which drops elements
        self.elements.lineEdit().textEdited.connect(lambda _text: self._typing())
        self.elements.valueChanged.connect(self._count_changed)
        self.elements_row = QWidget()
        self.elements_row.setVisible(False)
        counting = QHBoxLayout(self.elements_row)
        counting.setContentsMargins(0, 0, 0, 0)
        label = QLabel(text_for("gui.values.elements"))
        label.setBuddy(self.elements)
        counting.addWidget(label)
        counting.addWidget(self.elements)
        counting.addStretch(1)
        self.values = ValueTree()
        self.values.setVisible(False)
        self.values.edited.connect(self._tree_edited)
        self.table.setItemDelegate(self._delegate)

        def button(name: str) -> QPushButton:
            push = QPushButton(text_for(f"gui.cases.{name}"))
            push.setAccessibleName(push.text())
            push.setEnabled(False)
            return push

        self.add_button = button("add")
        self.copy_button = button("copy")
        self.remove_button = button("remove")
        self.reload_button = button("reload")
        self.ranges_button = QPushButton(text_for("gui.ranges.button"))
        self.ranges_button.setAccessibleName(self.ranges_button.text())
        self.ranges_button.setEnabled(False)
        self.stubs_button = QPushButton(text_for("gui.stubs.button"))
        self.stubs_button.setAccessibleName(self.stubs_button.text())
        self.stubs_button.setEnabled(False)
        self.save_button = button("save")

        actions = QHBoxLayout()
        for action in (self.add_button, self.copy_button, self.ranges_button, self.stubs_button, self.remove_button):
            actions.addWidget(action)
        actions.addStretch(1)
        actions.addWidget(self.reload_button)
        actions.addWidget(self.save_button)
        layout = QVBoxLayout(self)
        layout.addWidget(self.heading)
        layout.addWidget(self.message)
        layout.addWidget(self.table, 1)
        layout.addWidget(self.elements_row)
        layout.addWidget(self.values, 1)
        layout.addLayout(actions)
        self.setTabOrder(self.table, self.elements)
        self.setTabOrder(self.elements, self.values)

        self.table.itemChanged.connect(self._changed)
        self.table.currentCellChanged.connect(lambda *_cells: self._current_changed())
        self.add_button.clicked.connect(self.add)
        self.copy_button.clicked.connect(self.copy)
        self.remove_button.clicked.connect(self.remove)
        self.ranges_button.clicked.connect(self.add_ranges)
        self.stubs_button.clicked.connect(self.configure_stubs)
        self.save_button.clicked.connect(self.save)
        self.reload_button.clicked.connect(self.reload)

    # -- showing -------------------------------------------------------------

    def open_function(
        self, tree: Tree, unit: str, function: str, file: str = "", case_id: str = ""
    ) -> bool:
        """Show the function's cases; False when the user keeps the unsaved ones instead."""
        self._commit()
        now = self.session
        same = now is not None and (now.root, now.unit, now.function) == (tree.root, unit, function)
        if not (same and now is not None and now.dirty and file in ("", now.file)):
            if not self.confirm_leave():
                return False
            self.session = CaseEditSession.open(tree.root, tree.analysis, unit, function, file)
            self._fill()
        units = [n for n in tree.node.walk() if n.kind == "unit"] if tree.node else []
        environments = {n.environment for n in units if n.unit == unit}
        self._other_units = sorted({n.unit for n in units if n.environment in environments} - {unit})
        self._select(case_id)
        return True

    def _fill(self) -> None:
        session = self.session
        current, column = self._current_id(), max(self.table.currentColumn(), 0)
        self.table.blockSignals(True)
        self.table.clear()
        self.table.setRowCount(0)
        if session is None:
            self.table.setColumnCount(0)
            self.heading.clear()
            self.message.setText(text_for("gui.cases.none"))
        else:
            headers = [text_for("gui.cases.column.id"), *(c.title for c in session.columns), text_for("gui.cases.column.notes")]
            self.table.setColumnCount(len(headers))
            self.table.setHorizontalHeaderLabels(headers)
            for number, shown in enumerate(session.columns, start=1):
                header = QTableWidgetItem(shown.title)
                header.setToolTip(shown.why_not)
                self.table.setHorizontalHeaderItem(number, header)
            rows = session.rows()
            self.table.setRowCount(len(rows))
            for row, case_id in enumerate(rows):
                self.table.setItem(row, 0, self._cell(case_id))
                for number, shown in enumerate(session.columns, start=1):
                    self.table.setItem(row, number, self._value_cell(case_id, shown))
                self.table.setItem(row, len(headers) - 1, self._cell("; ".join(session.problems(case_id))))
            self.heading.setText(
                text_for("gui.cases.title", function=session.function, unit=session.unit, file=session.file)
            )
            notes = [session.error]
            if session.other_files:
                notes.append(text_for("gui.cases.other_files", files=", ".join(session.other_files)))
            self.message.setText("\n".join(filter(None, notes)))
            self.table.resizeColumnsToContents()
            for number in range(1, len(headers) - 1):
                self.table.setColumnWidth(number, min(self.table.columnWidth(number), _WIDEST))
        self.table.blockSignals(False)
        self.values.clear()
        self._select(current, column)
        self._show_values()

    @staticmethod
    def _cell(text: str) -> QTableWidgetItem:
        item = QTableWidgetItem(text)
        item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
        return item

    def _value_cell(self, case_id: str, column: Column) -> QTableWidgetItem:
        item = QTableWidgetItem()
        self._show(item, case_id, column)
        return item

    def _show(self, item: QTableWidgetItem, case_id: str, column: Column) -> None:
        session = self.session
        assert session is not None
        why = session.why_not(case_id, column)
        value = text = session.value(case_id, column)
        editable, tip = column.editable and not why, why
        if column.composite or column.counted:
            leaves = session.leaves(case_id, column)
            given = ", ".join(f"{path.lstrip('.')}={leaf}" for path, leaf in leaves.items())
            if column.counted and column.section == "parameters":
                text = f"{value} {given}".strip()
                if self._in_tree(case_id, column):
                    tip = text_for("gui.cases.why.elements")
            elif leaves or column.section != "parameters":
                # Given member by member in the tree; the cell only sums them up. A parameter
                # with none can still be given as one expression.
                text = given or value
                editable, tip = False, why or text_for("gui.cases.why.tree")
        flag = Qt.ItemFlag.ItemIsEditable
        item.setText(text)
        item.setData(_VALUE, value)
        item.setFlags(item.flags() | flag if editable else item.flags() & ~flag)
        item.setToolTip(tip)

    def _in_tree(self, case_id: str, column: Column) -> bool:
        session = self.session
        shape = None if session is None else session.shape(case_id, column)
        return shape is not None and shape["kind"] in COMPOSITE

    def _column_at(self, number: int) -> Column | None:
        session = self.session
        if session is None or not 0 < number <= len(session.columns):
            return None
        return session.columns[number - 1]

    def _shape_at(self, number: int) -> dict[str, Any] | None:
        column = self._column_at(number)
        return None if column is None else column.shape

    def _current_changed(self) -> None:
        self._buttons()
        self._show_values()

    def _show_values(self) -> None:
        """Show the count and the tree of the current cell, where it has them."""
        session, column, case_id = self.session, self._column_at(self.table.currentColumn()), self._current_id()
        usable = session is not None and column is not None and bool(case_id) and not session.why_not(case_id, column)
        in_tree = usable and column is not None and self._in_tree(case_id, column)
        counted = usable and column is not None and column.counted and column.section == "parameters"
        shape = session.shape(case_id, column) if counted and session is not None and column is not None else None
        self.elements.blockSignals(True)
        self.elements.setValue((shape or {}).get("length", 0))  # also forgets a count typed for another cell
        self.elements.blockSignals(False)
        self.elements.setToolTip(text_for("gui.values.elements_hint", name=column.name if column else ""))
        self.elements_row.setVisible(counted)
        if in_tree and session is not None and column is not None:
            self.values.show_value(session, case_id, column)
        else:
            self.values.commit()
        self.values.setVisible(in_tree)

    def _count_changed(self, count: int) -> None:
        item = self.table.currentItem()
        if item is not None:
            item.setText(f"[{count}]" if count else "")

    def _tree_edited(self, problem: str) -> None:
        session, column = self.session, self._column_at(self.table.currentColumn())
        row, case_id = self.table.currentRow(), self._current_id()
        if session is None or column is None:
            return
        self._show_row(row, case_id, column)
        self.message.setText(problem or session.error)
        self._buttons()

    def _show_row(self, row: int, case_id: str, edited: Column) -> None:
        """Show an edit: in its cell, in what is expected of the same parameter, and in the notes."""
        if self.session is not None:
            notes = "; ".join(self.session.problems(case_id))
            self.table.blockSignals(True)
            for number, column in enumerate(self.session.columns, start=1):
                item = self.table.item(row, number)
                if column.name == edited.name and item is not None:
                    self._show(item, case_id, column)
            self.table.setItem(row, self.table.columnCount() - 1, self._cell(notes))
            self.table.blockSignals(False)

    def _current_id(self) -> str:
        return self._id_at(self.table.currentRow())

    def _id_at(self, row: int) -> str:
        item = self.table.item(row, 0)
        return item.text() if item is not None else ""

    def _select(self, case_id: str, column: int = 0) -> None:
        for row in range(self.table.rowCount()):
            if self._id_at(row) == case_id:
                self.table.setCurrentCell(row, column)
                break
        self._buttons()

    def _buttons(self) -> None:
        session = self.session
        row = bool(self._current_id())
        adding = session is not None and session.can_add
        self.add_button.setEnabled(adding)
        self.copy_button.setEnabled(adding and row)
        self.ranges_button.setEnabled(adding and row and session is not None and bool(ranged_columns(session)))
        self.remove_button.setEnabled(session is not None and row)
        self.stubs_button.setEnabled(row and session is not None and session.dependencies is not None)
        self.save_button.setEnabled(session is not None and session.dirty)
        self.reload_button.setEnabled(session is not None)

    # -- editing -------------------------------------------------------------

    def _typing(self) -> None:
        self.save_button.setEnabled(True)

    def _commit(self) -> None:
        """Take in the value of a cell still being typed."""
        self.values.commit()
        self.elements.interpretText()
        if self.table.state() == QAbstractItemView.State.EditingState:
            editor = self._delegate.editor
            self.table.commitData(editor)
            self.table.closeEditor(editor, QAbstractItemDelegate.EndEditHint.NoHint)

    def _changed(self, item: QTableWidgetItem) -> None:
        session = self.session
        if session is None or not 0 < item.column() <= len(session.columns):
            return
        case_id = self._id_at(item.row())
        column = session.columns[item.column() - 1]
        problem = session.set_value(case_id, column, item.text())
        self.message.setText(problem or session.error)
        self._show_row(item.row(), case_id, column)
        self._show_values()
        self._buttons()

    def add(self) -> None:
        if self.session is not None:
            self._commit()
            new = self.session.add()
            self._fill()
            self._select(new)

    def copy(self) -> None:
        if self.session is not None and self._current_id():
            self._commit()
            new = self.session.copy(self._current_id())
            self._fill()
            self._select(new)

    def add_ranges(self) -> None:
        """Copies of the current case, one per value the ranges stand for."""
        self._commit()
        session, base = self.session, self._current_id()
        if session is None or not base:
            return
        dialog = RangeDialog(self, session, base)
        if dialog.exec() != QDialog.DialogCode.Accepted or not dialog.made.rows:
            return
        first = ""
        for values, invalid in zip(dialog.made.rows, dialog.made.invalid, strict=True):
            new = session.copy(base)
            first = first or new
            # A derived input has no known result; a ranged one keeps the base case's.
            if dialog.boundary.isChecked():
                session.clear_expected(new)
            for column in dialog.columns:
                if column.name in values:
                    session.set_value(new, column, values[column.name])
            if invalid:
                session.mark_robust(new)
        self._fill()
        self._select(first)

    def stub_dialog(self) -> StubDialog | None:
        """The stub view of the current case, or None when there is nothing to show it for."""
        self._commit()
        session, case_id = self.session, self._current_id()
        if session is None or session.dependencies is None or not case_id:
            return None
        return StubDialog(self, session, case_id, self._other_units)

    def configure_stubs(self) -> None:
        dialog = self.stub_dialog()
        if dialog is not None:
            dialog.exec()
            self._buttons()

    def remove(self) -> None:
        if self.session is not None and self._current_id():
            self._commit()
            self.session.remove(self._current_id())
            self._fill()

    # -- saving --------------------------------------------------------------

    def save(self) -> bool:
        """True when nothing is left unsaved."""
        self._commit()
        session = self.session
        if session is None or not session.dirty:
            self._buttons()
            return True
        if session.comments:
            answer = QMessageBox.question(
                self,
                text_for("gui.cases.save"),
                text_for("gui.cases.lose_comments", count=session.comments, file=session.file),
                _Buttons.Save | _Buttons.Cancel,
                _Buttons.Cancel,
            )
            if answer != _Buttons.Save:
                return False
        error = session.save(discard_comments=bool(session.comments))
        if error:
            self.message.setText(error)
            self.save_failed.emit()
            return False
        self._fill()
        self.saved.emit()
        return True

    def reload(self) -> None:
        """Read the file again, after asking about unsaved edits."""
        session = self.session
        if session is None or not self.confirm_leave():
            return
        self.session = CaseEditSession.open(session.root, session.analysis, session.unit, session.function, session.file)
        self._fill()

    def confirm_leave(self) -> bool:
        """True when nothing is unsaved, or the user saved or discarded it."""
        self._commit()
        session = self.session
        if session is None or not session.dirty:
            return True
        answer = QMessageBox.question(
            self,
            text_for("gui.cases.unsaved_title"),
            text_for("gui.cases.unsaved", function=session.function, file=session.file),
            _Buttons.Save | _Buttons.Discard | _Buttons.Cancel,
            _Buttons.Cancel,
        )
        if answer == _Buttons.Save:
            return self.save()
        if answer != _Buttons.Discard:
            return False
        self.session = None
        self._fill()
        return True

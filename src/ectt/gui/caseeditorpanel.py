# implements: TOOL-UIX-150
"""The Test cases tab: one row per case of a function, saved through ``test-case-save``."""

from __future__ import annotations

from PySide6.QtCore import QModelIndex, Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemDelegate,
    QAbstractItemView,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ectt.core.text import message as text_for
from ectt.gui.caseeditor import CaseEditSession
from ectt.gui.treemodel import Tree

__all__ = ["CaseEditorPanel"]

_Buttons = QMessageBox.StandardButton


class _Delegate(QStyledItemDelegate):
    """Typing in a cell enables Save at once, so a click on it takes the value in."""

    typed = Signal()
    #: The editor last opened; only used while the table is editing.
    editor: QWidget

    def createEditor(self, parent: QWidget, option: QStyleOptionViewItem, index: QModelIndex) -> QWidget:  # type: ignore[override]
        editor = self.editor = super().createEditor(parent, option, index)
        if isinstance(editor, QLineEdit):
            editor.textEdited.connect(lambda _text: self.typed.emit())
        return editor


class CaseEditorPanel(QWidget):
    #: Emitted after the file is written.
    saved = Signal()
    #: Emitted when a save is refused, so the reason can be shown.
    save_failed = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.session: CaseEditSession | None = None
        self.heading = QLabel()
        self.message = QLabel(text_for("gui.cases.none"))
        for label in (self.heading, self.message):
            label.setWordWrap(True)
            label.setTextFormat(Qt.TextFormat.PlainText)
        self.heading.setAccessibleName(text_for("gui.cases.heading"))
        self.message.setAccessibleName(text_for("gui.cases.messages"))
        self.table = QTableWidget()
        self.table.setAccessibleName(text_for("gui.cases.table"))
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectItems)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.verticalHeader().setVisible(False)
        self._delegate = _Delegate(self.table)
        self._delegate.typed.connect(self._typing)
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
        self.save_button = button("save")

        actions = QHBoxLayout()
        for action in (self.add_button, self.copy_button, self.remove_button):
            actions.addWidget(action)
        actions.addStretch(1)
        actions.addWidget(self.reload_button)
        actions.addWidget(self.save_button)
        layout = QVBoxLayout(self)
        layout.addWidget(self.heading)
        layout.addWidget(self.message)
        layout.addWidget(self.table, 1)
        layout.addLayout(actions)

        self.table.itemChanged.connect(self._changed)
        self.table.currentCellChanged.connect(lambda *_cells: self._buttons())
        self.add_button.clicked.connect(self.add)
        self.copy_button.clicked.connect(self.copy)
        self.remove_button.clicked.connect(self.remove)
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
                    why = session.why_not(case_id, shown)
                    editable = shown.editable and not why
                    self.table.setItem(row, number, self._cell(session.value(case_id, shown), editable, why))
                self.table.setItem(row, len(headers) - 1, self._cell("; ".join(session.problems(case_id))))
            self.heading.setText(
                text_for("gui.cases.title", function=session.function, unit=session.unit, file=session.file)
            )
            notes = [session.error]
            if session.other_files:
                notes.append(text_for("gui.cases.other_files", files=", ".join(session.other_files)))
            self.message.setText("\n".join(filter(None, notes)))
            self.table.resizeColumnsToContents()
        self.table.blockSignals(False)
        self._select(current, column)

    @staticmethod
    def _cell(text: str, editable: bool = False, why_not: str = "") -> QTableWidgetItem:
        item = QTableWidgetItem(text)
        if not editable:
            item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
        item.setToolTip(why_not)
        return item

    def _note(self, row: int, case_id: str) -> None:
        if self.session is not None:
            notes = "; ".join(self.session.problems(case_id))
            self.table.blockSignals(True)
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
        self.remove_button.setEnabled(session is not None and row)
        self.save_button.setEnabled(session is not None and session.dirty)
        self.reload_button.setEnabled(session is not None)

    # -- editing -------------------------------------------------------------

    def _typing(self) -> None:
        self.save_button.setEnabled(True)

    def _commit(self) -> None:
        """Take in the value of a cell still being typed."""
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
        session.set_value(case_id, column, item.text())
        self.table.blockSignals(True)
        item.setText(session.value(case_id, column))
        self.table.blockSignals(False)
        self._note(item.row(), case_id)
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

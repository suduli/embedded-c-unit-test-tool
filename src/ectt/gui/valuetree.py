# implements: TOOL-UIX-160, TOOL-UIX-170
"""The members and elements of one structured value, as a tree of typed cells.

It reads and writes only the :class:`CaseEditSession`; nothing is saved here.
Children are made when a node is opened, so a long array costs nothing until then.
"""

from __future__ import annotations

from collections import Counter

from PySide6.QtCore import QModelIndex, QPersistentModelIndex, Qt, Signal
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import (
    QAbstractItemDelegate,
    QAbstractItemView,
    QComboBox,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QTreeWidget,
    QTreeWidgetItem,
    QWidget,
)

from ectt.core.text import message as text_for
from ectt.gui.caseeditor import CaseEditSession, Column
from ectt.tcm.valueshape import COMPOSITE, Shape

__all__ = ["ValueTree", "choices"]

_PATH = Qt.ItemDataRole.UserRole
_SHAPE = Qt.ItemDataRole.UserRole + 1
# shortcut: a longer array is offered up to here; page it when a project needs more.
_MOST_ELEMENTS = 1024


def choices(shape: Shape | None) -> list[str]:
    """What a list offers for a leaf, "" meaning not given; empty when it is typed."""
    if shape is None or shape["kind"] not in ("enum", "bool"):
        return []
    return ["", *(shape["names"] if shape["kind"] == "enum" else ("0", "1"))]


def list_editor(parent: QWidget, shape: Shape | None, value: str) -> QComboBox | None:
    """A list of names for an enumeration, keeping a stored value that is not among them."""
    offered = choices(shape)
    if not offered:
        return None
    box = QComboBox(parent)
    box.addItems(offered if value in offered else [*offered, value])
    box.setCurrentText(value)
    return box


class _Delegate(QStyledItemDelegate):
    #: The editor last opened; only used while the tree is editing.
    editor: QWidget

    def createEditor(
        self, parent: QWidget, option: QStyleOptionViewItem, index: QModelIndex | QPersistentModelIndex
    ) -> QWidget:
        if index.column() != 1:
            return None  # type: ignore[return-value]  # only values are edited
        shape = index.model().index(index.row(), 0, index.parent()).data(_SHAPE)
        self.editor = list_editor(parent, shape, str(index.data() or "")) or super().createEditor(parent, option, index)
        return self.editor


class ValueTree(QTreeWidget):
    #: Emitted after an edit, with why it was refused or "".
    edited = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self._session: CaseEditSession | None = None
        self._column: Column | None = None
        self._shape: Shape | None = None
        self._case = ""
        self.setColumnCount(3)
        self.setHeaderLabels([text_for(f"gui.values.{name}") for name in ("field", "value", "type")])
        self.setAccessibleName(text_for("gui.values.table"))
        self.setEditTriggers(
            QAbstractItemView.EditTrigger.DoubleClicked
            | QAbstractItemView.EditTrigger.EditKeyPressed
            | QAbstractItemView.EditTrigger.AnyKeyPressed
        )
        self.setTabKeyNavigation(False)
        self._delegate = _Delegate(self)
        self.setItemDelegate(self._delegate)
        self.itemExpanded.connect(self._fill)
        self.itemChanged.connect(self._changed)

    def show_value(self, session: CaseEditSession, case_id: str, column: Column) -> None:
        shape = session.shape(case_id, column)
        shown = (self._session, self._case, self._column, self._shape)
        if shown == (session, case_id, column, shape) and self.topLevelItemCount():
            self.refresh()
            return
        self.commit()
        self._session, self._case, self._column = session, case_id, column
        self._shape = shape
        self.clear()
        assert shape is not None
        self._add(self.invisibleRootItem(), shape, "")
        first = self.topLevelItem(0)
        if shape.get("length") == 1 and first is not None:
            self.expandItem(first)
        self.resizeColumnToContents(0)

    def _add(self, parent: QTreeWidgetItem, shape: Shape, path: str) -> None:
        if shape["kind"] == "array":
            count = min(shape["length"], _MOST_ELEMENTS)
            below = [(f"[{i}]", f"{path}[{i}]", shape["element"]) for i in range(count)]
        else:
            below = [(m["name"], f"{path}.{m['name']}", m) for m in shape["members"]]
        given = self._given()
        self.blockSignals(True)
        for name, child_path, child in below:
            item = QTreeWidgetItem(parent, [name, "", child["type"]])
            item.setData(0, _PATH, child_path)
            item.setData(0, _SHAPE, child)
            if child["kind"] in COMPOSITE:
                item.setChildIndicatorPolicy(QTreeWidgetItem.ChildIndicatorPolicy.ShowIndicator)
            self._value(item, given)
        self.blockSignals(False)

    def _fill(self, item: QTreeWidgetItem) -> None:
        if not item.childCount() and item.data(0, _SHAPE)["kind"] in COMPOSITE:
            self._add(item, item.data(0, _SHAPE), item.data(0, _PATH))

    def _given(self) -> Counter[str]:
        """How many values are given below each path."""
        assert self._session is not None and self._column is not None
        leaves = self._session.leaves(self._case, self._column)
        return Counter(path[:end] for path in leaves for end, sign in enumerate(path) if end and sign in ".[")

    def _value(self, item: QTreeWidgetItem, given: Counter[str]) -> None:
        session, column = self._session, self._column
        assert session is not None and column is not None
        shape, path = item.data(0, _SHAPE), item.data(0, _PATH)
        if shape["kind"] in COMPOSITE:
            item.setText(1, str(given[path] or ""))
            return
        item.setText(1, session.value(self._case, column, path))
        why = session.why_not(self._case, column, path)
        item.setToolTip(1, why)
        editable = not why and shape["kind"] != "unsupported"
        flag = Qt.ItemFlag.ItemIsEditable
        item.setFlags(item.flags() | flag if editable else item.flags() & ~flag)

    def refresh(self) -> None:
        """Show the values the session holds now."""
        given = self._given()
        self.blockSignals(True)
        stack = [self.topLevelItem(i) for i in range(self.topLevelItemCount())]
        while stack:
            item = stack.pop()
            if item is not None:
                self._value(item, given)
                stack += [item.child(i) for i in range(item.childCount())]
        self.blockSignals(False)

    def _changed(self, item: QTreeWidgetItem, number: int) -> None:
        if number != 1 or self._session is None or self._column is None:
            return
        problem = self._session.set_value(self._case, self._column, item.text(1), item.data(0, _PATH))
        self.refresh()
        self.edited.emit(problem)

    def commit(self) -> None:
        """Take in the value of a cell still being typed."""
        if self.state() == QAbstractItemView.State.EditingState:
            editor = self._delegate.editor
            self.commitData(editor)
            self.closeEditor(editor, QAbstractItemDelegate.EndEditHint.NoHint)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        item = self.currentItem()
        # From the name column too, the keys that edit reach the value.
        edits = event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_F2)
        if edits and item is not None and item.flags() & Qt.ItemFlag.ItemIsEditable:
            self.editItem(item, 1)
            return
        super().keyPressEvent(event)

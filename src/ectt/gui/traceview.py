# implements: TOOL-UIX-310
"""The Traceability tab: requirement, linked test cases, their results, and the test and source behind each.

Everything shown is the answer of ``trace-matrix``; the window computes no status of its own.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QShowEvent
from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QSplitter,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ectt.core.text import message as text_for
from ectt.gui.enginerun import EngineRun
from ectt.gui.feedback import MessageLabel
from ectt.gui.resultspanel import show_source
from ectt.gui.sourceview import SourceView
from ectt.gui.treemodel import Tree

__all__ = ["TracePanel"]

_PLACE = Qt.ItemDataRole.UserRole


class TracePanel(QWidget):
    #: ``(environment, unit, case id)`` of the result the user wants to see.
    result_requested = Signal(str, str, str)

    def __init__(self) -> None:
        super().__init__()
        self._tree: Tree | None = None
        self._run: EngineRun | None = None
        self._due = False  # the tree changed and the matrix has not been read since
        self.requirements = QLineEdit()
        self.requirements.setPlaceholderText(text_for("gui.trace.requirements_hint"))
        self.browse = QPushButton(text_for("gui.trace.browse"))
        self.refresh = QPushButton(text_for("gui.trace.refresh"))
        label = QLabel(text_for("gui.trace.requirements"))
        label.setBuddy(self.requirements)
        self.requirements.setAccessibleName(text_for("gui.trace.requirements"))
        self.filter = QLineEdit()
        self.filter.setPlaceholderText(text_for("gui.trace.filter"))
        self.filter.setAccessibleName(text_for("gui.trace.filter"))
        self.summary = MessageLabel(text_for("gui.trace.no_tree"))
        self.tree = QTreeWidget()
        self.tree.setAccessibleName(text_for("gui.trace.tree"))
        self.tree.setHeaderLabels([text_for("gui.trace.column.what"), text_for("gui.trace.column.status")])
        self.tree.setTabKeyNavigation(False)
        header = self.tree.header()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.source = SourceView()
        self.source.setAccessibleName(text_for("gui.build.source"))
        self.source.show_message(text_for("gui.source.none"))
        self.detail = MessageLabel()
        self.open_test = QPushButton(text_for("gui.trace.open_test"))
        self.open_source = QPushButton(text_for("gui.trace.open_source"))
        self.show_result = QPushButton(text_for("gui.trace.show_result"))
        self._chosen(None)

        top = QHBoxLayout()
        top.addWidget(label)
        top.addWidget(self.requirements, 1)
        top.addWidget(self.browse)
        top.addWidget(self.refresh)
        shown = QWidget()
        right = QVBoxLayout(shown)
        right.setContentsMargins(0, 0, 0, 0)
        right.addWidget(self.detail)
        right.addWidget(self.source, 1)
        buttons = QHBoxLayout()
        for button in (self.open_test, self.open_source, self.show_result):
            buttons.addWidget(button)
        buttons.addStretch(1)
        right.addLayout(buttons)
        left = QWidget()
        column = QVBoxLayout(left)
        column.setContentsMargins(0, 0, 0, 0)
        column.addWidget(self.filter)
        column.addWidget(self.tree, 1)
        split = QSplitter(Qt.Orientation.Horizontal)
        split.addWidget(left)
        split.addWidget(shown)
        split.setStretchFactor(0, 1)
        split.setStretchFactor(1, 1)
        layout = QVBoxLayout(self)
        layout.addLayout(top)
        layout.addWidget(self.summary)
        layout.addWidget(split, 1)

        self.refresh.clicked.connect(lambda _checked: self.read())
        self.requirements.returnPressed.connect(self.read)
        self.browse.clicked.connect(lambda _checked: self._browse())
        self.filter.textChanged.connect(lambda _text: self._filter())
        self.tree.currentItemChanged.connect(lambda item, _before: self._chosen(item))
        self.open_test.clicked.connect(lambda _checked: self._open(test=True))
        self.open_source.clicked.connect(lambda _checked: self._open(test=False))
        self.show_result.clicked.connect(lambda _checked: self._ask_result())

    @property
    def busy(self) -> bool:
        return self._run is not None

    def show_tree(self, tree: Tree | None) -> None:
        """A tree was loaded or dropped: what was shown may be out of date."""
        if tree is None or (self._tree is not None and tree.root != self._tree.root):
            self.requirements.clear()  # a path of another project
        self.stop()
        self._tree = tree
        self.tree.clear()
        self._chosen(None)
        self.summary.setText(text_for("gui.trace.no_tree" if tree is None else "gui.trace.reading"))
        self._due = tree is not None
        if self.isVisible():
            self._read_if_due()

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        self._read_if_due()

    def _read_if_due(self) -> None:
        if self._due:  # reading builds the whole tree again, so only for someone who looks
            self.read()

    def read(self) -> None:
        """Ask ``trace-matrix`` in the background and show its answer."""
        self.stop()
        tree = self._tree
        if tree is None:
            return
        self._due = False
        argv = ["trace-matrix", "--root", tree.root]
        if tree.analysis:
            argv += ["--analysis", tree.analysis]
        named = self.requirements.text().strip()
        if named:
            argv += ["--requirements", str(Path(tree.root) / named)]  # an absolute path stays as it is
        self.tree.clear()
        self._chosen(None)
        self.summary.setText(text_for("gui.trace.reading"))
        self._run = EngineRun([argv], self)
        self._run.done.connect(self._done)
        self._run.start()

    def stop(self) -> None:
        if self._run is not None:
            self._run.cancel(wait=True)

    def _browse(self) -> None:
        start = self._tree.root if self._tree is not None else ""
        path, _filter = QFileDialog.getOpenFileName(
            self, text_for("gui.trace.browse_title"), start, text_for("gui.trace.browse_filter")
        )
        if path:
            self.requirements.setText(path)
            self.read()

    def _done(self, results: Any) -> None:
        self._run = None
        if results is None:
            return
        result = results[-1]
        if not result.ok or not isinstance(result.data, dict):
            self.summary.setText(result.error or text_for("gui.coverage.no_answer"))
            return
        self._show(result.data)

    def _show(self, data: dict[str, Any]) -> None:
        self.tree.clear()
        for row in data["rows"]:
            name = row["requirement_id"]
            if row["in_requirements_file"] is False:
                name = text_for("gui.trace.unknown_requirement", requirement=name)
            elif row["title"]:
                name = f"{name}  {row['title']}"
            item = QTreeWidgetItem(self.tree, [name, row["verdict"]])
            for link in row["links"]:
                status = link["status"]
                if link["unreviewed"]:
                    status = text_for("gui.trace.unreviewed", status=status)
                # "@" marks an id that more than one unit uses, so the unit is shown with it.
                self._add_test(item, link["locations"], status, qualify="@" in link["test_id"])
            if not row["links"]:
                QTreeWidgetItem(item, [text_for("gui.trace.no_test")])
        unlinked = data["unlinked_tests"]
        if unlinked:
            group = QTreeWidgetItem(self.tree, [text_for("gui.trace.unlinked_tests", count=len(unlinked))])
            for test in unlinked:
                self._add_test(group, test["locations"], "", qualify=True)
        if data["problems"]:
            group = QTreeWidgetItem(self.tree, [text_for("gui.trace.problems", count=len(data["problems"]))])
            for problem in data["problems"]:
                QTreeWidgetItem(group, [problem]).setToolTip(0, problem)
        self.summary.setText(self._summary(data))
        self._filter()

    @staticmethod
    def _add_test(
        parent: QTreeWidgetItem, places: list[dict[str, Any]], status: str, *, qualify: bool
    ) -> None:
        first = places[0]
        name = first["case_id"]
        if qualify:
            name = text_for("gui.trace.test", case=name, unit=first["unit"])
        test = QTreeWidgetItem(parent, [name, status])
        test.setData(0, _PLACE, first)
        for place in places:
            where = text_for(
                "gui.trace.place", environment=place["environment"] or text_for("gui.trace.no_environment"),
                unit=place["unit"],
            )
            outcome = place["outcome"]
            if place["stale"]:
                outcome += f" ({text_for('gui.tree.stale')})"
            QTreeWidgetItem(test, [where, outcome]).setData(0, _PLACE, place)

    @staticmethod
    def _summary(data: dict[str, Any]) -> str:
        figures = data["verdict_figures"]
        if not data["rows"]:
            said = [text_for("gui.trace.none")]
        else:
            said = [text_for("gui.trace.summary", total=figures["requirement_rows"], **figures["verdicts"])]
        if data["requirements_file"] is None:
            said.append(text_for("gui.trace.no_file"))
        else:
            without = sum(not row["links"] for row in data["rows"])
            said.append(text_for("gui.trace.without", count=without, unknown=len(data["unknown_requirements"])))
        return " ".join(said)

    def _filter(self) -> None:
        wanted = self.filter.text().strip().casefold()
        for number in range(self.tree.topLevelItemCount()):
            item = self.tree.topLevelItem(number)
            if item is not None:
                item.setHidden(wanted not in _words(item).casefold())

    def _chosen(self, item: QTreeWidgetItem | None) -> None:
        place = item.data(0, _PLACE) if item is not None else None
        for button in (self.open_test, self.open_source):
            button.setEnabled(bool(place))
        self.show_result.setEnabled(bool(place and place["environment"]))
        self.detail.setText("\n".join(place["notes"]) if place else "")
        if place:
            self._open(test=True)
        else:
            self.source.show_message(text_for("gui.source.none"))

    def _open(self, *, test: bool) -> None:
        item = self.tree.currentItem()
        place = item.data(0, _PLACE) if item is not None else None
        if not place or self._tree is None:
            return
        path, line = (place["file"], place["line"]) if test else (place["unit"], place["function_line"])
        if not path:
            self.source.show_message(text_for("gui.results.no_file", reported=place["case_id"]))
            return
        show_source(self.source, self._tree.root, path, line)

    def _ask_result(self) -> None:
        item = self.tree.currentItem()
        place = item.data(0, _PLACE) if item is not None else None
        if place:
            self.result_requested.emit(place["environment"], place["unit"], place["case_id"])


def _words(item: QTreeWidgetItem | None) -> str:
    """Every text under a top-level item: an id, a title, a test or a unit can be searched for."""
    if item is None:
        return ""
    return "\n".join([item.text(0), *(_words(item.child(i)) for i in range(item.childCount()))])

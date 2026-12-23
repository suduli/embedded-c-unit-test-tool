"""The Tree tab: the project tree with status, filters, and actions on the selected node.

The numbers come from ``project-tree`` and runs are engine commands in separate processes; this
module only shows them (TOOL-UIX-110 to 140).
"""

from __future__ import annotations

import os
from pathlib import Path

from PySide6.QtCore import (
    QItemSelection,
    QItemSelectionModel,
    QModelIndex,
    QProcess,
    Qt,
    Signal,
)
from PySide6.QtGui import QColor, QGuiApplication, QStandardItem, QStandardItemModel
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QSplitter,
    QTreeView,
    QVBoxLayout,
    QWidget,
)

from ectt.core.text import message as text_for
from ectt.gui import theme
from ectt.gui.commandline import kill_process_tree, process_command, show_command
from ectt.gui.commandlog import (
    LOG,
    LogEntry,
    cancelled_outcome,
    exit_outcome,
    failed_outcome,
)
from ectt.gui.environments import ProjectSession
from ectt.gui.results import RunProgress
from ectt.gui.resultspanel import show_source
from ectt.gui.treemodel import (
    Tree,
    can_build_anyway,
    load_tree,
    plan_runs,
    report_text,
    status_choices,
)
from ectt.rep.tree import OUTCOMES, Node, filter_tree, find_node

__all__ = ["TreePanel"]

_ID = Qt.ItemDataRole.UserRole
_NAME_MIN = 240


def _coverage(node: Node, metric: str = "") -> str:
    covered = getattr(node, f"{metric}_covered") if metric else node.covered
    total = getattr(node, f"{metric}_total") if metric else node.total
    if not total:
        return text_for("gui.tree.no_data")
    return f"{100 * covered / total:.1f}% ({covered}/{total})"


class TreePanel(QWidget):
    #: Emitted with the loaded tree (or None) each time it is read.
    loaded = Signal(object)
    #: Emitted with the node whose cases are to be edited.
    edit_requested = Signal(object)

    def __init__(self, session: ProjectSession) -> None:
        super().__init__()
        self._session = session
        self.tree: Tree | None = None
        self._queue: list[list[str]] = []
        self._plan: list[list[list[str]]] = []
        self._process: QProcess | None = None
        self._entry: LogEntry | None = None
        self._cancelled = False
        self.progress: RunProgress | None = None
        self._errors = ""

        def line(name: str) -> QLineEdit:
            field = QLineEdit()
            field.setPlaceholderText(text_for(f"gui.tree.{name}"))
            field.setAccessibleName(text_for(f"gui.tree.{name}"))
            return field

        self.analysis = line("analysis")
        self.cflags = line("cflags")
        self.match = line("match")
        self.below = line("below")
        self.status = QComboBox()
        self.status.setAccessibleName(text_for("gui.tree.status"))
        for choice in status_choices():
            self.status.addItem(choice or text_for("gui.tree.any_status"), choice)

        self.model = QStandardItemModel(self)
        self.view = QTreeView()
        self.view.setModel(self.model)
        self.view.setUniformRowHeights(True)
        self.view.setSelectionMode(QTreeView.SelectionMode.ExtendedSelection)
        self.view.setEditTriggers(QTreeView.EditTrigger.NoEditTriggers)
        self.view.setAccessibleName(text_for("gui.tree.label"))
        self.view.setAlternatingRowColors(True)
        header = self.view.header()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self._rebuilding = False
        self.view.expanded.connect(lambda _index: self._grow_name())
        self.view.collapsed.connect(lambda _index: self._grow_name())
        # A scheme change sets a new palette; the cell colours are rebuilt from it.
        app = QGuiApplication.instance()
        if isinstance(app, QGuiApplication):
            app.paletteChanged.connect(lambda _palette: self.show_tree())

        self.message = QLabel()
        self.message.setWordWrap(True)
        self.message.setTextFormat(Qt.TextFormat.PlainText)
        self.details = QPlainTextEdit()
        self.details.setReadOnly(True)
        self.details.setAccessibleName(text_for("gui.tree.details"))
        self.console = QPlainTextEdit()
        self.console.setReadOnly(True)
        self.console.setAccessibleName(text_for("gui.console.label"))

        def button(name: str) -> QPushButton:
            push = QPushButton(text_for(f"gui.tree.{name}"))
            push.setEnabled(False)
            return push

        self.load_button = button("load")
        self.load_button.setEnabled(True)
        self.run_button = button("run")
        self.cancel_button = button("cancel")
        self.open_button = button("open")
        self.report_button = button("report")
        self.edit_button = button("edit")

        filters = QHBoxLayout()
        for widget in (self.match, self.status, self.below):
            filters.addWidget(widget)
        actions = QHBoxLayout()
        for action in (self.run_button, self.cancel_button, self.open_button, self.edit_button, self.report_button):
            actions.addWidget(action)
        lower = QSplitter(Qt.Orientation.Horizontal)
        lower.addWidget(self.details)
        lower.addWidget(self.console)
        split = QSplitter(Qt.Orientation.Vertical)
        split.addWidget(self.view)
        split.addWidget(lower)
        split.setStretchFactor(0, 5)
        split.setStretchFactor(1, 1)
        lower.setMinimumHeight(96)

        layout = QVBoxLayout(self)
        top = QHBoxLayout()
        top.addWidget(self.analysis, 1)
        top.addWidget(self.load_button)
        layout.addLayout(top)
        layout.addLayout(filters)
        layout.addWidget(self.message)
        layout.addWidget(split, 1)
        self.bar = QProgressBar()
        self.bar.setVisible(False)
        self.status_line = QLabel()
        self.status_line.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self.bar)
        layout.addWidget(self.status_line)
        layout.addWidget(self.cflags)
        layout.addLayout(actions)

        self.load_button.clicked.connect(self.load)
        self.match.textChanged.connect(self.show_tree)
        self.below.textChanged.connect(self.show_tree)
        self.status.currentIndexChanged.connect(self.show_tree)
        self.view.selectionModel().currentChanged.connect(self._selected)
        self.view.selectionModel().selectionChanged.connect(self._selected)
        self.run_button.clicked.connect(self.run)
        self.cancel_button.clicked.connect(self.cancel)
        self.open_button.clicked.connect(self.open_file)
        self.report_button.clicked.connect(self.save_report)
        self.edit_button.clicked.connect(self.request_edit)

    # -- showing -------------------------------------------------------------

    def load(self) -> bool:
        """Read the open project's tree; the selection and what was open stay where they can."""
        if not self._session.root:
            self.tree = None
            self.message.setText(text_for("gui.tree.no_project"))
            self.show_tree()
            self.loaded.emit(None)
            return False
        tree, error = load_tree(self._session.root, self.analysis.text().strip())
        self.tree = tree
        if tree is None:
            self.message.setText(error)
        else:
            self.message.setText("\n".join(tree.problems[:5]))
            self.message.setToolTip("\n".join(tree.problems))
        self.show_tree()
        self.loaded.emit(tree)
        return tree is not None

    def _threshold(self) -> float | None:
        text = self.below.text().strip()
        if not text:
            return None
        try:
            value = float(text)
        except ValueError:
            return None
        return value if 0 <= value <= 100 else None

    def show_tree(self) -> None:
        # Opening each node would measure the column once per node: measure once, at the end.
        self._rebuilding = True
        try:
            self._show_tree()
        finally:
            self._rebuilding = False

    def _show_tree(self) -> None:
        keep = self.selected_id()
        chosen = set(self.selected_ids())
        expanded = self._expanded()
        self.model.clear()
        headers = ["name", *OUTCOMES, "coverage", "branches", "functions", "stale"]
        self.model.setHorizontalHeaderLabels([text_for(f"gui.tree.column.{h}") for h in headers])
        if self.tree is None:
            self._selected()
            return
        match, status, below = self.match.text().strip(), str(self.status.currentData()), self._threshold()
        shown = filter_tree(self.tree.node, match=match, status=status, coverage_below=below)
        if shown is None:
            self._selected()
            return
        items: dict[str, QStandardItem] = {}

        def add(parent: QStandardItem, node: Node) -> None:
            name = QStandardItem(node.name)
            name.setData(node.id, _ID)
            cells = [QStandardItem(str(node.counts[o] or "")) for o in OUTCOMES]
            for cell, outcome in zip(cells, OUTCOMES, strict=True):
                colour = theme.outcome_colour(outcome) if node.counts[outcome] else None
                if colour:
                    cell.setForeground(QColor(colour))
            stale = QStandardItem(text_for("gui.tree.stale") if node.stale else "")
            stale.setForeground(QColor(theme.current().stale))
            cells += [QStandardItem(_coverage(node)), QStandardItem(_coverage(node, "branch")),
                      QStandardItem(_coverage(node, "function")), stale]
            parent.appendRow([name, *cells])
            items[node.id] = name
            for child in node.children:
                add(name, child)

        add(self.model.invisibleRootItem(), shown)
        if match or status or below is not None:
            self.view.expandAll()
        else:
            for node_id, item in items.items():
                if node_id in expanded or node_id == shown.id:
                    self.view.expand(item.index())
        if keep in items:
            # Current only: under multi-selection setCurrentIndex would also select the row.
            self.view.selectionModel().setCurrentIndex(
                items[keep].index(), QItemSelectionModel.SelectionFlag.NoUpdate
            )
        flags = QItemSelectionModel.SelectionFlag.Select | QItemSelectionModel.SelectionFlag.Rows
        for node_id in chosen & items.keys():
            self.view.selectionModel().select(items[node_id].index(), flags)
        # Commit them: Qt replaces the last selection made when Shift extends from the current row.
        self.view.selectionModel().select(QItemSelection(), QItemSelectionModel.SelectionFlag.Select)
        self._fit_name()
        self._selected()

    def _grow_name(self) -> None:
        # Opening a node can only need more room; a width the user dragged wider is kept.
        if self._rebuilding:
            return
        before = self.view.columnWidth(0)
        self._fit_name()
        self.view.setColumnWidth(0, max(before, self.view.columnWidth(0)))

    def _fit_name(self) -> None:
        # Only the rows showing are measured, so this is cheap; it runs again when a node opens or closes.
        self.view.resizeColumnToContents(0)
        self.view.setColumnWidth(0, max(self.view.columnWidth(0) + theme.SPACE_4, _NAME_MIN))

    def _expanded(self) -> set[str]:
        found: set[str] = set()

        def visit(parent: QModelIndex) -> None:
            for row in range(self.model.rowCount(parent)):
                index = self.model.index(row, 0, parent)
                if self.view.isExpanded(index):
                    found.add(index.data(_ID))
                    visit(index)

        visit(QModelIndex())
        return found

    def selected_id(self) -> str:
        index = self.view.currentIndex()
        return str(index.siblingAtColumn(0).data(_ID) or "") if index.isValid() else ""

    def selected_ids(self) -> list[str]:
        """The highlighted nodes: what Run runs. A row the filter hides is no longer selected."""
        return [str(index.data(_ID)) for index in self.view.selectionModel().selectedRows(0)]

    def selected(self) -> Node | None:
        """The selected node with all its children, whatever the filter hides."""
        if self.tree is None:
            return None
        return find_node(self.tree.node, self.selected_id())

    def _selected(self, *_args: object) -> None:
        node = self.selected()
        running = self._process is not None
        self.run_button.setEnabled(bool(self.selected_ids()) and not running)
        self.open_button.setEnabled(node is not None and bool(node.file))
        self.report_button.setEnabled(node is not None)
        # A case that is not in a .tests file is hand-written C.
        self.edit_button.setEnabled(
            node is not None and (node.kind == "function" or (node.kind == "case" and node.file.endswith(".tests")))
        )
        self.load_button.setEnabled(not running)
        self.cancel_button.setEnabled(running)
        if node is not None:
            self.details.setPlainText("\n".join([node.id, *node.notes]))

    # -- actions -------------------------------------------------------------

    def open_file(self) -> bool:
        """Show the file behind the node, read only."""
        node = self.selected()
        if node is None or self.tree is None or not node.file:
            return False
        if node.source_file:
            return not show_source(self.details, self.tree.root, node.source_file, node.source_line)
        return not show_source(self.details, self.tree.root, node.file, node.line)

    def request_edit(self) -> None:
        node = self.selected()
        if node is not None:
            self.edit_requested.emit(node)

    def save_report(self) -> bool:
        node = self.selected()
        if node is None or self.tree is None:
            return False
        path, _filter = QFileDialog.getSaveFileName(
            self, text_for("gui.tree.report"), str(Path(self.tree.root) / "report.json"), "JSON (*.json)"
        )
        if not path:
            return False
        text, error = report_text(self.tree, node.id)
        if not error:
            try:
                Path(path).write_text(text, encoding="utf-8", newline="\n")
            except OSError as exc:
                error = str(exc)
        self.message.setText(error or text_for("gui.tree.saved", path=path))
        return not error

    def run(self) -> None:
        if self.tree is None or self._process is not None:
            return
        runs, why = plan_runs(self.tree, self.selected_ids())
        self.console.clear()
        plan: list[list[list[str]]] = []
        planned: list[int] = []
        for unit_run in runs:
            commands, refusal = unit_run.commands(self.tree, self.cflags.text())
            if refusal:
                self.console.appendPlainText(refusal)
            else:
                plan.append(commands)
                planned.append(unit_run.expected)
        self.message.setText(why)
        if not plan:
            return
        self.start(plan, planned)

    def start(self, plan: list[list[list[str]]], planned: list[int]) -> None:
        """Run each unit's commands in turn, showing progress."""
        self._plan, self._queue, self._cancelled = plan, [], False
        self.progress = RunProgress(planned)
        self._units = len(plan)
        self.bar.setVisible(True)
        self._next()

    def _show_progress(self) -> None:
        progress = self.progress
        if progress is None:
            return
        self.bar.setRange(0, max(progress.total, 1))
        self.bar.setValue(progress.done)
        now = progress.current or (text_for("gui.tree.building") if progress.building else "")
        self.status_line.setText(
            text_for(
                "gui.tree.progress",
                unit=progress.unit + 1,
                units=self._units,
                done=progress.done,
                total=progress.total,
                now=now,
            )
        )

    def _next(self) -> None:
        if not self._queue:
            if self.progress is not None and len(self._plan) < self._units:
                self.progress.finish_unit()
            if not self._plan or self._cancelled:
                self._finish_run()
                return
            if self.progress is not None:
                self.progress.start_unit(self._units - len(self._plan))
            self._queue = self._plan.pop(0)
        argv = self._queue.pop(0)
        self.console.appendPlainText("$ " + show_command(argv))
        if argv and argv[0] == "build-run":
            argv = [*argv, "--progress"]
        program, arguments = process_command(argv)
        self._entry = LOG.begin(argv, os.getcwd())  # the argv that runs, including --progress
        process = QProcess(self)
        process.readyReadStandardError.connect(self._read_errors)
        process.finished.connect(self._step_finished)
        process.errorOccurred.connect(self._step_failed)
        self._process = process
        self._errors = ""
        self._selected()
        self._show_progress()
        process.start(program, arguments)

    def _read_errors(self, last: bool = False) -> None:
        """Progress lines move the bar; anything else the command says goes to the console."""
        if self._process is None:
            return
        self._errors += bytes(self._process.readAllStandardError().data()).decode("utf-8", errors="replace")
        lines = self._errors.split("\n")
        self._errors = "" if last else lines.pop()
        for line in (raw.rstrip("\r") for raw in lines):
            if self.progress is not None and self.progress.feed(line):
                self._show_progress()
            elif line:
                self.console.appendPlainText(line)

    def _take_output(self) -> None:
        if self._process is not None:
            self._read_errors(last=True)
            data = bytes(self._process.readAllStandardOutput().data())
            self.console.appendPlainText(data.decode("utf-8", errors="replace").rstrip("\n"))
            self._process.deleteLater()
            self._process = None

    def _record(self, outcome: str) -> None:
        if self._entry is not None:
            LOG.finish(self._entry, outcome)

    def _step_failed(self, error: QProcess.ProcessError) -> None:
        if error == QProcess.ProcessError.FailedToStart and self._process is not None:
            self._record(failed_outcome())
            self.console.appendPlainText(self._process.errorString())
            self._process = None
            self._queue, self._plan = [], []
            self._finish_run()

    def _step_finished(self, code: int, status: QProcess.ExitStatus) -> None:
        command = self._process.arguments()[2] if self._process is not None else ""
        self._record(exit_outcome(code, crashed=status == QProcess.ExitStatus.CrashExit))
        self._take_output()
        self.console.appendPlainText(text_for("gui.exit", code=code))
        if code and command == "generate-harness" and not self._cancelled:
            if self._queue and can_build_anyway(self._queue[0]):
                self.console.appendPlainText(text_for("gui.tree.harness_kept"))
            else:
                self._queue = []  # without a harness this unit cannot be built
        self._next()

    def _finish_run(self) -> None:
        done = text_for("gui.tree.cancelled" if self._cancelled else "gui.tree.finished")
        self.bar.setVisible(False)
        self.status_line.setText(done)
        self.progress = None
        self.load()
        self.console.appendPlainText(done)
        self._selected()

    def cancel(self) -> None:
        if self._process is not None:
            self._cancelled = True
            self._queue, self._plan = [], []
            self._record(cancelled_outcome())
            kill_process_tree(self._process.processId())
            self._process.kill()

    def stop(self) -> None:
        """Stop a run and wait, when the window closes."""
        process = self._process
        if process is not None:
            self._record(cancelled_outcome())
            self._process = None
            self._queue, self._plan = [], []
            process.finished.disconnect()
            kill_process_tree(process.processId())
            process.kill()
            process.waitForFinished(5000)

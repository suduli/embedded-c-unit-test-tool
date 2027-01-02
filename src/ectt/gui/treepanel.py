"""The Tree tab: the project tree with status, filters, and actions on the selected node.

The numbers come from ``project-tree`` and runs are engine commands in separate processes; this
module only shows them (TOOL-UIX-110 to 140).
"""

from __future__ import annotations

import os
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import (
    QElapsedTimer,
    QEvent,
    QEventLoop,
    QItemSelection,
    QItemSelectionModel,
    QModelIndex,
    QObject,
    QProcess,
    Qt,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QGuiApplication,
    QResizeEvent,
    QStandardItem,
    QStandardItemModel,
)
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSplitter,
    QTabWidget,
    QTreeView,
    QVBoxLayout,
    QWidget,
)

from ectt.bld.diagnostics import BuildDiagnostic
from ectt.core.text import message as text_for
from ectt.gui import consolelinks, debuglaunch, theme
from ectt.gui.build import BuildReport, parse_report
from ectt.gui.commandline import kill_process_tree, process_command, show_command
from ectt.gui.commandlog import (
    LOG,
    LogEntry,
    cancelled_outcome,
    exit_outcome,
    failed_outcome,
)
from ectt.gui.coverage import percent
from ectt.gui.engine import EngineResult
from ectt.gui.enginerun import EngineRun
from ectt.gui.environments import ProjectSession
from ectt.gui.errors import ErrorReader, ask_for_error_fields, ended, explain_fields
from ectt.gui.feedback import MessageLabel
from ectt.gui.results import FinishedTest, RunOutcome, RunProgress
from ectt.gui.resultspanel import show_source
from ectt.gui.runview import ElidedLabel
from ectt.gui.sourceview import SourceView
from ectt.gui.treemodel import (
    Tree,
    build_tree,
    can_build_anyway,
    load_commands,
    load_tree,
    plan_runs,
    report_text,
    status_choices,
)
from ectt.rep.tree import OUTCOMES, Node, filter_tree, find_node

__all__ = ["TreePanel"]

_ID = Qt.ItemDataRole.UserRole
_NAME_MIN = 240
_COLUMNS = ("name", *OUTCOMES, "coverage", "branches", "functions", "stale", "state")
_STATE = len(_COLUMNS) - 1
#: Narrower than this the tree shows each node's name and state only; the other columns need the room.
_WIDE = 760


def _coverage(node: Node, metric: str = "") -> str:
    covered = getattr(node, f"{metric}_covered") if metric else node.covered
    total = getattr(node, f"{metric}_total") if metric else node.total
    if not total:
        return text_for("gui.tree.no_data")
    return f"{percent(covered, total)}% ({covered}/{total})"


def _state(node: Node) -> tuple[str, str]:
    """A node's state in a few characters, and the palette field that colours it."""
    counts = node.counts
    if node.kind == "case":
        text = text_for(f"gui.outcome.{node.outcome or 'not_run'}")
    elif total := sum(counts.values()):
        text = text_for("gui.tree.badge.ratio", passed=counts["pass"], total=total)
    else:
        text = ""
    worst = next((o for o in ("fail", "error", "timeout") if counts[o]), "" if counts["not_run"] else "pass")
    if node.stale:
        return f"{text} {text_for('gui.tree.stale')}".strip(), "stale"
    return text, theme.OUTCOME_FIELD.get(worst, "muted")

#: Height the tabs under the tree ask for; the tree asks for three times as much.
_DEFAULT_LOWER = 3 * theme.TARGET


class TreePanel(QWidget):
    #: Emitted with the loaded tree (or None) each time it is read.
    load_changed = Signal()
    loaded = Signal(object)
    #: Emitted with the node whose cases are to be edited.
    edit_requested = Signal(object)
    #: A run began, with how many tests are planned.
    run_started = Signal(int)
    #: The numbers moved: tests done, tests in all, and what is happening now.
    progressed = Signal(int, int, str)
    #: One test ended (a ``FinishedTest``).
    test_finished = Signal(object)
    #: The run is over and the tree is loaded again (a ``RunOutcome``).
    run_finished = Signal(object)
    #: Nothing could be run, or a command did not start, and why.
    refused = Signal(str)

    def __init__(self, session: ProjectSession) -> None:
        super().__init__()
        self._session = session
        self.tree: Tree | None = None
        self._queue: list[list[str]] = []
        self._plan: list[list[list[str]]] = []
        self._process: QProcess | None = None
        self._complaints: list[str] = []  # what the running command itself said went wrong
        self._loading: EngineRun | None = None
        self._debug: EngineRun | None = None  # building a test for the debugger
        self._debug_commands: list[list[str]] = []
        self._debug_said = ""  # of a command refused on the way, kept above the result
        self._after: list[Callable[[], None]] = []  # what waits for the load under way
        self._entry: LogEntry | None = None
        self._cancelled = False
        #: Asks whether to generate stubs for the listed units; a test replaces it.
        self.confirm_stubs: Callable[[list[str]], bool] = self.ask_stubs
        self.progress: RunProgress | None = None
        self._errors = ""
        self.report: BuildReport | None = None  # what the last build of a run said
        self._units: tuple[tuple[str, str], ...] = ()  # (environment, unit) of each planned unit
        self._left_out: tuple[tuple[str, int], ...] = ()
        self._clock = QElapsedTimer()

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
        self.view.setIndentation(theme.SPACE_4)
        header = self.view.header()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self._whole_units = False  # the run takes every test of a unit, so a test file that cannot be read matters
        self._fitted = 0  # the name width last set here; any other width was dragged by the user
        self.view.viewport().installEventFilter(self)
        self._rebuilding = False
        self.view.expanded.connect(lambda _index: self._grow_name())
        self.view.collapsed.connect(lambda _index: self._grow_name())
        # A scheme change sets a new palette; the cell colours are rebuilt from it.
        app = QGuiApplication.instance()
        if isinstance(app, QGuiApplication):
            app.paletteChanged.connect(lambda _palette: self.show_tree())

        self.message = MessageLabel()
        self.message.hide()  # until it says something: an empty line would push the tree down
        self.details = SourceView()
        self.details.setAccessibleName(text_for("gui.tree.details"))
        self.console = QPlainTextEdit()
        self.console.setReadOnly(True)
        self.console.setAccessibleName(text_for("gui.console.label"))
        consolelinks.attach(self.console, self._open_location)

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
        self.debug_button = button("debug")

        theme.primary(self.run_button)
        self.cancel_button.setMinimumHeight(theme.TARGET)

        filters = QHBoxLayout()
        filters.addWidget(self.status, 1)
        filters.addWidget(self.below, 1)
        run_row = QHBoxLayout()
        run_row.addWidget(self.run_button, 2)
        run_row.addWidget(self.debug_button, 1)  # not a fourth in the row below: too wide for the narrowest window
        run_row.addWidget(self.cancel_button, 1)
        actions = QHBoxLayout()
        for action in (self.open_button, self.edit_button, self.report_button):
            actions.addWidget(action)
        inputs = QWidget()
        fields = QVBoxLayout(inputs)
        for field, name in ((self.analysis, "analysis"), (self.cflags, "cflags")):
            label = QLabel(text_for(f"gui.tree.{name}"))
            label.setWordWrap(True)
            label.setBuddy(field)
            fields.addWidget(label)
            fields.addWidget(field)
        fields.addStretch(1)
        self.lower_tabs = lower = QTabWidget()
        lower.addTab(self.details, text_for("gui.tree.details_tab"))
        lower.addTab(self.console, text_for("gui.tree.output_tab"))
        scroll = QScrollArea()
        scroll.setWidget(inputs)
        scroll.setWidgetResizable(True)
        lower.addTab(scroll, text_for("gui.tree.advanced"))
        split = QSplitter(Qt.Orientation.Vertical)
        split.addWidget(self.view)
        split.addWidget(lower)
        split.setStretchFactor(0, 3)
        split.setStretchFactor(1, 1)
        split.setSizes([3 * _DEFAULT_LOWER, _DEFAULT_LOWER])  # the size hints alone leave the tree no rows
        self.details.show_message(text_for("gui.tree.details_none"))

        layout = QVBoxLayout(self)
        top = QHBoxLayout()
        top.addWidget(self.match, 1)
        top.addWidget(self.load_button)
        layout.addLayout(top)
        layout.addLayout(filters)
        layout.addWidget(self.message)
        layout.addWidget(split, 1)
        self.bar = QProgressBar()
        self.bar.setVisible(False)
        self.status_line = ElidedLabel()  # it holds the name of a test, which must not widen the panel
        layout.addWidget(self.bar)
        layout.addWidget(self.status_line)
        layout.addLayout(run_row)
        layout.addLayout(actions)

        self.load_button.clicked.connect(lambda _checked=False: self.load_async())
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
        self.debug_button.clicked.connect(lambda _checked=False: self.debug())

    # -- showing -------------------------------------------------------------

    def load(self) -> bool:
        """Read the tree and wait for it. The window itself uses ``load_async``."""
        self._drop_load()
        if not self._session.root:
            self.tree = None
            self._tell(text_for("gui.tree.no_project"))
            self.show_tree()
            self.loaded.emit(None)
            self._loaded_all()
            return False
        shown = self._show_loaded(*load_tree(self._session.root, self.analysis.text().strip()))
        self._loaded_all()
        return shown

    @property
    def loading(self) -> bool:
        return self._loading is not None

    def load_async(self, then: Callable[[], None] | None = None) -> None:
        """Read the tree in other processes, so the window stays usable and Cancel works.

        A newer load replaces one under way; ``then`` is called once a load has ended, however it ended.
        """
        if then is not None:
            self._after.append(then)
        self._drop_load()
        if not self._session.root:
            self.load()
            return
        analysis = self.analysis.text().strip()
        commands = load_commands(self._session.root, analysis)
        run = self._loading = EngineRun(commands, self)
        run.stepped.connect(lambda step: self._load_step(step, len(commands)))
        run.done.connect(lambda results: self._load_done(run, analysis, results))
        self.bar.setRange(0, len(commands))
        self.bar.setVisible(True)
        run.start()
        self._selected()
        self.load_changed.emit()

    def wait_loaded(self) -> bool:
        """Handle events until no load is under way; whether there is a tree."""
        while self._loading is not None:
            QApplication.processEvents(QEventLoop.ProcessEventsFlag.WaitForMoreEvents, 100)
        return self.tree is not None

    def forget(self) -> None:
        """Drop the tree: it belongs to a project that is no longer open."""
        self.tree = None
        self.show_tree()
        self.loaded.emit(None)

    def cancel_load(self) -> None:
        """Stop the load under way; the tree stays as it was."""
        if self._loading is not None:
            self._loading.cancel()

    def _drop_load(self, wait: bool = False) -> None:
        run, self._loading = self._loading, None  # first, so that its ``done`` is ignored
        if run is not None:
            run.cancel(wait)
            run.deleteLater()
            self.bar.setVisible(False)

    def _load_step(self, step: int, steps: int) -> None:
        self.bar.setValue(step)
        self.status_line.setText(text_for("gui.tree.loading", step=step + 1, steps=steps))

    def _load_done(self, run: EngineRun, analysis: str, results: list[EngineResult] | None) -> None:
        if run is not self._loading:
            return
        self._loading = None
        run.deleteLater()
        self.bar.setVisible(False)
        self.status_line.setText("")
        if results is None:
            self._tell(text_for("gui.tree.load_cancelled"))
            self._selected()
        else:
            self._show_loaded(*build_tree(analysis, results))
        self._loaded_all()
        self.load_changed.emit()

    def _loaded_all(self) -> None:
        after, self._after = self._after, []
        for then in after:
            then()

    def _show_loaded(self, tree: Tree | None, error: str) -> bool:
        if tree is None:
            self._tell(error)
        self._adopt(tree)
        return tree is not None

    def _adopt(self, tree: Tree | None) -> None:
        self.tree = tree
        if tree is not None:
            kinds = {node.kind for node in tree.node.walk()}
            no_functions = not tree.analysis and "unit" in kinds and "function" not in kinds
            self._tell("\n".join([*tree.problems[:5], *([text_for("gui.tree.no_functions")] if no_functions else [])]))
            self.message.setToolTip("\n".join(tree.problems))
        self.show_tree()
        self.loaded.emit(tree)

    def take_analysis(self) -> bool:
        """Load again when the analysis box was changed since the tree was read; a bad path keeps the old tree."""
        typed = self.analysis.text().strip()
        if self.tree is None or typed == self.tree.analysis:
            return True
        tree, error = load_tree(self._session.root, typed)
        if tree is None:
            self._tell(error)
            self.refused.emit(error)
            return False
        self._adopt(tree)
        return True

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
        self.model.setHorizontalHeaderLabels([text_for(f"gui.tree.column.{h}") for h in _COLUMNS])
        self._show_columns()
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
            words, tone = _state(node)
            state = QStandardItem(words)
            state.setForeground(QColor(getattr(theme.current(), tone)))
            cells += [QStandardItem(_coverage(node)), QStandardItem(_coverage(node, "branch")),
                      QStandardItem(_coverage(node, "function")), stale, state]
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
        # A width the user dragged wider is kept.
        if self._rebuilding:
            return
        before = self.view.columnWidth(0)
        dragged = before != self._fitted
        self._fit_name()
        if dragged:
            self.view.setColumnWidth(0, max(before, self.view.columnWidth(0)))

    def _fit_name(self) -> None:
        # Only the rows showing are measured, so this is cheap; it runs again when a node opens or closes.
        self.view.resizeColumnToContents(0)
        width = max(self.view.columnWidth(0) + theme.SPACE_4, _NAME_MIN)
        if self._narrow:  # the state column then ends at the right edge
            self.view.resizeColumnToContents(_STATE)
            width = max(width, self.view.viewport().width() - self.view.columnWidth(_STATE))
        self.view.setColumnWidth(0, width)
        self._fitted = width

    @property
    def _narrow(self) -> bool:
        return self.width() < _WIDE

    def _show_columns(self) -> None:
        # Hidden in the view only: the model always holds every column. Emptying the model forgets this, so it is set again.
        for column in range(1, _STATE):
            self.view.setColumnHidden(column, self._narrow)

    def _tell(self, text: str) -> None:
        self.message.setText(text)
        self.message.setVisible(bool(text))

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        if self.model.columnCount():
            self._show_columns()
            self._fit_name()

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        # The tree gets its new width after the panel's own resize event, so the state column is placed again here.
        if (
            isinstance(event, QResizeEvent)
            and watched is self.view.viewport()
            and event.size().width() != event.oldSize().width()
            and self.model.columnCount()
        ):
            self._grow_name()
        return super().eventFilter(watched, event)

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
        busy = running or self.loading or self.debugging
        self.run_button.setEnabled(bool(self.selected_ids()) and not busy)
        self.debug_button.setEnabled(
            not busy and node is not None and node.kind == "case" and len(self.selected_ids()) == 1
            and self.tree is not None and node.environment in self.tree.runnable
        )
        self.open_button.setEnabled(node is not None and bool(node.file))
        self.report_button.setEnabled(node is not None)
        # A case that is not in a .tests file is hand-written C; its harness is known once it has run.
        self.edit_button.setEnabled(
            node is not None and (node.kind == "function" or (node.kind == "case" and (
                node.file.endswith(".tests") or node.source_file.endswith(".c"))))
        )
        self.load_button.setEnabled(not running)
        self.cancel_button.setEnabled(running or self.loading or self.debugging)
        if node is not None:
            self.details.show_message("\n".join([node.id, *node.notes]))

    # -- actions -------------------------------------------------------------

    def open_file(self) -> bool:
        """Show the file behind the node, read only."""
        node = self.selected()
        if node is None or self.tree is None or not node.file:
            return False
        self.lower_tabs.setCurrentWidget(self.details)
        if node.source_file:
            return not show_source(self.details, self.tree.root, node.source_file, node.source_line)
        return not show_source(self.details, self.tree.root, node.file, node.line)

    def _open_location(self, found: BuildDiagnostic) -> None:
        self.lower_tabs.setCurrentWidget(self.details)
        show_source(self.details, self.tree.root if self.tree is not None else "", found.file, found.line)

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
        self._tell(error or text_for("gui.tree.saved", path=path))
        return not error

    @property
    def debugging(self) -> bool:
        return self._debug is not None

    def debug(self) -> None:
        """Build the selected test for a debugger and open one on it in a console (TOOL-UIX-230)."""
        if self.running or self.loading or self.debugging or not self.take_analysis():
            return
        node = self.selected()
        if node is None or self.tree is None or node.kind != "case":
            return
        runs, why = plan_runs(self.tree, node.id)
        commands: list[list[str]] = []
        if runs:
            unit_run = runs[0]
            if names := unit_run.missing_stubs(self.tree):
                asked = text_for("gui.tree.stubs_item", unit=unit_run.unit, names=", ".join(names))
                unit_run = replace(unit_run, make_stubs=self.confirm_stubs([asked]))
            commands, why = unit_run.debug_commands(self.tree, self.cflags.text())
        if not commands:
            self._tell(why)
            return
        self._tell(text_for("gui.debug.preparing", test=node.test_id))
        self._start_debug(commands)

    def _start_debug(self, commands: list[list[str]], said: str = "") -> None:
        self._debug_commands, self._debug_said = commands, said
        self._debug = EngineRun(commands, self)
        self._debug.done.connect(self._debug_prepared)
        self._selected()
        self._debug.start()

    def _debug_prepared(self, results: list[EngineResult] | None) -> None:
        self._debug = None
        self._selected()
        if results is None:
            self._tell(text_for("gui.debug.cancelled"))
            return
        last = results[-1]
        view = last.data or {}
        if len(results) < len(self._debug_commands) and can_build_anyway(self._debug_commands[-1]):
            # As Run does: a harness that is not generated again is built as it is.
            self._start_debug(self._debug_commands[-1:], f"{last.error}\n{text_for('gui.tree.harness_kept')}")
            return
        self.lower_tabs.setCurrentWidget(self.console)
        if last.code or "argv" not in view:
            said = [self._debug_said, *view.get("diagnostics", []), last.error]
            self.console.setPlainText("\n".join(said).strip())
            self._tell(text_for("gui.debug.failed"))
            return
        where = (text_for("gui.debug.launch_json", path=view["launch_json"])
                 if view["launch_json"] else view["launch_json_kept"])
        self.console.setPlainText("\n".join(filter(None, [self._debug_said, where])))
        opened = "gui.debug.opened" if view["stops_at"] == "function" else "gui.debug.opened_test"
        self._tell(
            debuglaunch.open_console(view["argv"], view["cwd"])
            or text_for(opened, test=view["test"], function=view["breakpoint"])
        )

    @property
    def running(self) -> bool:
        return self._process is not None

    @property
    def cancelling(self) -> bool:
        return self.running and self._cancelled

    def run(self) -> None:
        self._run(self.selected_ids())

    def run_nodes(self, ids: list[str]) -> None:
        """Run these nodes, whatever is selected."""
        self._run(ids)

    def run_all(self) -> None:
        if self.tree is not None:
            self._run([self.tree.node.id])

    def ask_stubs(self, units: list[str]) -> bool:
        answer = QMessageBox.question(
            self, text_for("gui.tree.stubs_title"), text_for("gui.tree.stubs_ask", units="\n".join(units))
        )
        return answer == QMessageBox.StandardButton.Yes

    def _run(self, ids: list[str]) -> None:
        if (self.tree is None or self._process is not None or self.loading or self.debugging
                or not self.take_analysis()):
            return
        runs, why = plan_runs(self.tree, ids)
        self._whole_units = any(not unit_run.select for unit_run in runs)
        self.console.setPlainText(why)
        plan: list[list[list[str]]] = []
        refusals = [why] if why else []
        untested: list[str] = []  # refusals of units without a test: they cost the run nothing
        planned: list[int] = []
        units: list[tuple[str, str]] = []
        missing = {(u.environment, u.unit): names for u in runs if (names := u.missing_stubs(self.tree))}
        asked_for = [text_for("gui.tree.stubs_item", unit=unit, names=", ".join(names))
                     for (_env, unit), names in missing.items()]
        generate = bool(missing) and self.confirm_stubs(list(dict.fromkeys(asked_for)))
        for unit_run in runs:
            key = (unit_run.environment, unit_run.unit)
            if generate and key in missing:
                unit_run = replace(unit_run, make_stubs=True)  # noqa: PLW2901
            commands, refusal = unit_run.commands(self.tree, self.cflags.text())
            if refusal:
                self.console.appendPlainText(refusal)
                (refusals if unit_run.expected else untested).append(refusal)
            else:
                plan.append(commands)
                planned.append(unit_run.expected)
                units.append((unit_run.environment, unit_run.unit))
        self._tell(why)
        if plan:
            everywhere = replace(self.tree, runnable=frozenset(n.environment for n in self.tree.node.walk()))
            asked, _why = plan_runs(everywhere, ids)
            left_out = tuple((u.unit, u.expected) for u in asked if u.expected and (u.environment, u.unit) not in units)
            self.start(plan, planned, tuple(units), left_out)
        else:
            refusals += untested
        if refusals:  # after the start, which clears the messages of the run before
            self.refused.emit("\n".join(refusals))

    def start(
        self,
        plan: list[list[list[str]]],
        planned: list[int],
        units: tuple[tuple[str, str], ...] = (),
        left_out: tuple[tuple[str, int], ...] = (),
    ) -> None:
        """Run each unit's commands in turn, showing progress.

        ``left_out`` are chosen units that were refused, with their number of tests: a run without them is no success.
        """
        self._left_out = left_out
        self._plan, self._queue, self._cancelled = plan, [], False
        self.progress = RunProgress(planned)
        self._units = units or (("", ""),) * len(plan)
        self.bar.setVisible(True)
        self._clock.start()
        self.report = None
        self.run_started.emit(sum(planned))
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
                units=len(self._units),
                done=progress.done,
                total=progress.total,
                now=now,
            )
        )
        self.progressed.emit(progress.done, progress.total, now)

    def _next(self) -> None:
        if not self._queue:
            if self.progress is not None and len(self._plan) < len(self._units):
                self.progress.finish_unit()
            if not self._plan or self._cancelled:
                self._finish_run()
                return
            if self.progress is not None:
                self.progress.start_unit(len(self._units) - len(self._plan))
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
        ask_for_error_fields(process)
        self._process = process
        self._reader = ErrorReader()
        self._errors = ""
        self._complaints = []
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
                if self.progress.finished is not None:
                    self.test_finished.emit(FinishedTest(*self._units[self.progress.unit], *self.progress.finished))
            elif line and (kept := self._reader.feed(line)) is not None:
                self.console.appendPlainText(kept)
                if kept.startswith("ectt: "):
                    self._complaints.append(kept.removeprefix("ectt: "))

    def _take_output(self) -> None:
        if self._process is not None:
            self._read_errors(last=True)
            data = bytes(self._process.readAllStandardOutput().data())
            output = data.decode("utf-8", errors="replace").rstrip("\n")
            self.console.appendPlainText(output)
            report = parse_report(output)
            self.report = report or self.report
            if report is not None and report.outcome == "build_failed":
                self.console.appendPlainText("\n".join(report.raw))  # as lines, so their places can be opened
            if explanation := self._reader.finish():
                self.console.appendPlainText(explanation)
                self._complaints.append(explanation)  # its error line was held back from the complaints
            self._process.deleteLater()
            self._process = None

    def _record(self, outcome: str) -> None:
        if self._entry is not None:
            LOG.finish(self._entry, outcome)

    def _step_failed(self, error: QProcess.ProcessError) -> None:
        if error == QProcess.ProcessError.FailedToStart and self._process is not None:
            self._record(failed_outcome())
            problem = explain_fields({"category": "internal", "message": self._process.errorString()})
            self.console.appendPlainText(problem)
            self._process = None
            self._queue, self._plan = [], []
            self.refused.emit(problem)
            self._finish_run()

    def _step_finished(self, code: int, status: QProcess.ExitStatus) -> None:
        command = self._process.arguments()[2] if self._process is not None else ""
        self._record(exit_outcome(code, crashed=status == QProcess.ExitStatus.CrashExit))
        self._take_output()
        self.console.appendPlainText(ended(code))
        if code and self._complaints and not self._cancelled:
            self.refused.emit("\n".join(self._complaints))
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
        progress, self.progress = self.progress, None
        seconds = self._clock.elapsed() / 1000
        cancelled = self._cancelled
        units, left_out, whole = self._units, self._left_out, self._whole_units
        self.load_async(lambda: self._run_ended(done, progress, seconds, cancelled, units, left_out, whole))

    def _run_ended(
        self,
        done: str,
        progress: RunProgress | None,
        seconds: float,
        cancelled: bool,
        units: tuple[tuple[str, str], ...],
        left_out: tuple[tuple[str, int], ...],
        whole: bool,
    ) -> None:
        self.status_line.setText(done)
        unread = [p for p in self.tree.problems if p.split(": ")[0].endswith(".tests")] if self.tree is not None else []
        if cancelled or not whole:
            unread = []
        for problem in unread:
            self.console.appendPlainText(problem)
        self.console.appendPlainText(done)
        self._selected()
        if progress is not None:
            unrun = [units[i][1] for i in progress.unrun] + [unit for unit, _tests in left_out]
            total = progress.total + sum(tests for _unit, tests in left_out)
            self.run_finished.emit(RunOutcome(
                progress.counts, total, seconds, cancelled, () if cancelled else tuple(unrun),
                tuple(dict.fromkeys(problem.split(": ")[0] for problem in unread)),
            ))

    def cancel(self) -> None:
        if self._debug is not None:
            self._debug.cancel()
        elif self._process is None:
            self.cancel_load()
        else:
            self._cancelled = True
            self._queue, self._plan = [], []
            self.cancel_button.setEnabled(False)
            self._record(cancelled_outcome())
            kill_process_tree(self._process.processId())
            self._process.kill()

    def stop(self) -> None:
        """Stop a run or a load and wait, when the window closes."""
        self._after = []
        if self._debug is not None:
            self._debug.cancel(wait=True)
        self._drop_load(wait=True)
        process = self._process
        if process is not None:
            self._record(cancelled_outcome())
            self._process = None
            self._queue, self._plan = [], []
            process.finished.disconnect()
            kill_process_tree(process.processId())
            process.kill()
            process.waitForFinished(5000)

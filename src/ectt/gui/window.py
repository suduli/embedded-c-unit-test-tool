"""The application window: the tree at the left, the work area in the middle, the output below.

The panels keep their own logic. This module places them, gives them one toolbar, one status bar and one set of
shortcuts, and turns their signals into the run view, messages and the start page. The Operations tab is here too:
operation list, argument form, command line, console.

It opens on the guided page (``guidepage``) alone. "All tools" shows the other panels in its place.

Needs PySide6 (the optional ``gui`` extra). Running an operation starts the
engine's own command line in a separate process, so the interface stays
responsive and the console shows exactly what a terminal would (TOOL-UIX-010).
"""

from __future__ import annotations

import os
from collections.abc import Callable, Sequence
from pathlib import Path, PurePath

from PySide6.QtCore import QEvent, QProcess, Qt, QUrl
from PySide6.QtGui import (
    QAction,
    QActionGroup,
    QCloseEvent,
    QDesktopServices,
    QKeySequence,
)
from PySide6.QtWidgets import (
    QAbstractScrollArea,
    QApplication,
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QDockWidget,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QMainWindow,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QSplitter,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QToolBar,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ectt.api.catalogue import Catalogue, Operation, default_catalogue
from ectt.bld.diagnostics import BuildDiagnostic
from ectt.core.text import message as text_for
from ectt.gui import consolelinks, icons, motion, settings, theme
from ectt.gui.buildpanel import BuildPanel
from ectt.gui.caseeditorpanel import CaseEditorPanel
from ectt.gui.ceditor import CEditorPanel
from ectt.gui.commandline import (
    build_argv,
    kill_process_tree,
    missing_required,
    process_command,
    show_command,
)
from ectt.gui.commandlog import (
    LOG,
    LogEntry,
    cancelled_outcome,
    exit_outcome,
    failed_outcome,
)
from ectt.gui.consolepane import ConsolePane
from ectt.gui.coverage import last_document, report_argv
from ectt.gui.coveragepanel import CoveragePanel
from ectt.gui.errors import ErrorReader, ask_for_error_fields, ended, explain_fields
from ectt.gui.feedback import RunChip, ToastHost
from ectt.gui.guidepage import GuidePage
from ectt.gui.projectpanel import ProjectPanel
from ectt.gui.reportspanel import ReportsPanel
from ectt.gui.results import FinishedTest, RunOutcome
from ectt.gui.resultspanel import FAILED, ResultsPanel, show_source
from ectt.gui.runview import ElidedLabel, RunView
from ectt.gui.scopepanel import ScopePanel
from ectt.gui.startpage import Facts, StartPage
from ectt.gui.traceview import TracePanel
from ectt.gui.treepanel import TreePanel
from ectt.rep.tree import OUTCOMES, Node, find_node, unit_key

__all__ = ["MainWindow"]


_MINIMUM, _DEFAULT = (1024, 640), (1280, 800)
#: Raise it when the docks or toolbars change, so a layout saved by an older window is not applied.
_LAYOUT_VERSION = 1

#: Each action's keys. The menus, the tool tips and the shortcuts dialog all read them from the actions.
_KEYS = {
    "run": "F5",
    "cancel": "Shift+F5",
    "build": "F7",
    "generate_report": "F9",  # not Ctrl+R: a text field keeps that one for itself
    "next_problem": "F8",
    "previous_problem": "Shift+F8",
    "focus_tree": "Ctrl+1",
    "focus_work": "Ctrl+2",
    "focus_output": "Ctrl+3",
    "search": "Ctrl+F",
    "home": "Alt+Home",
    "open": "Ctrl+O",
    "shortcuts": "F1",
}
#: The toolbar's buttons for the other panels, and every action that only makes sense beside them.
_TOOL_BUTTONS = ("run", "cancel", "build", "coverage", "generate_report")
_WITH_ALL_TOOLS = (
    "build", "coverage", "report", "generate_report", "home", "next_problem", "previous_problem",
    "focus_tree", "focus_work", "focus_output", "search", "reset_layout",
)


def _first_few(items: Sequence[str]) -> list[str]:
    """A message must fit in the window, however many units it speaks of; the run output names them all."""
    shown = 3
    more = len(items) - shown
    return [*items[:shown], text_for("gui.toast.more", count=more)] if more > 0 else list(items)


class MainWindow(QMainWindow):
    """The Workbench: every panel of the application, placed and connected."""

    def __init__(self, catalogue: Catalogue | None = None) -> None:
        super().__init__()
        self._catalogue = catalogue if catalogue is not None else default_catalogue()
        self._fields: dict[str, QLineEdit | QCheckBox] = {}
        self._process: QProcess | None = None
        self._entry: LogEntry | None = None
        self._done: Callable[[bool], None] | None = None  # told how the command in _process ended
        self._stopped = False
        self.setWindowTitle(text_for("gui.window.title"))

        self.operations = QListWidget()
        self.operations.setAccessibleName(text_for("gui.operations.label"))
        self.operations.addItems(self._catalogue.names())

        self.summary = QLabel(text_for("gui.summary.none"))
        self.summary.setWordWrap(True)
        self.form = QFormLayout()
        self.command = QLineEdit()
        self.command.setReadOnly(True)
        self.command.setAccessibleName(text_for("gui.command.label"))
        self.run_button = QPushButton(text_for("gui.run"))
        self.run_button.setEnabled(False)
        self.console = QPlainTextEdit()
        self.console.setReadOnly(True)
        self.console.setAccessibleName(text_for("gui.console.label"))
        consolelinks.attach(self.console, self._open_location)
        self._reader, self._partial = ErrorReader(), ""

        right = QWidget()
        layout = QVBoxLayout(right)
        layout.addWidget(self.summary)
        layout.addLayout(self.form)
        layout.addWidget(QLabel(text_for("gui.command.label")))
        layout.addWidget(self.command)
        layout.addWidget(self.run_button)
        layout.addWidget(self.console, 1)

        split = QSplitter(Qt.Orientation.Horizontal)
        split.addWidget(self.operations)
        split.addWidget(right)
        split.setStretchFactor(1, 1)
        self.all_tools = True  # False: the guided page alone
        self._last_problem: tuple[str, int] | None = None
        self._shown_root = ""
        self._shown_environments: list[dict[str, object]] = []
        self._finished_build = ""
        self._run_of = self._build_of = ("", "")  # (root, name) of the project a run or a build started in
        self._make_panels(split)
        self._make_actions()
        self._place()
        self._connect()
        self.setMinimumSize(*_MINIMUM)
        self.resize(*_DEFAULT)
        self._default_layout = self._tools_layout = self.saveState(_LAYOUT_VERSION)
        self._restore_layout()
        self._project_changed()
        if not settings.flag("all_tools"):
            self._arrange(False)

    # -- building the window --------------------------------------------------

    def _make_panels(self, operations: QWidget) -> None:
        self.project = ProjectPanel()
        self.scope = ScopePanel(self.project.session)
        self.build = BuildPanel()
        self.tree = TreePanel(self.project.session)
        self.editor = CaseEditorPanel()
        self.c_editor = CEditorPanel(lambda: self.project.session.root, self._unit_files)
        self.results = ResultsPanel()
        self.coverage = CoveragePanel()
        self.reports = ReportsPanel()
        self.trace = TracePanel()
        self.console_pane = ConsolePane()
        self.start_page = StartPage()
        self.run_view = RunView()
        self.guide = GuidePage(self.project, self.scope, self.tree)
        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        for panel, name in (
            (self.start_page, "start"), (self.run_view, "run"), (self.project, "project"), (self.scope, "scope"),
            (self.build, "build"), (self.editor, "cases"),
            (self.c_editor, "csource"), (self.coverage, "coverage"), (self.reports, "reports"), (self.trace, "trace"),
            (operations, "operations"),
        ):
            self.tabs.addTab(panel, text_for(f"gui.tab.{name}"))
        self.output_tabs = QTabWidget()
        self.output_tabs.setDocumentMode(True)
        self.output_tabs.addTab(self.results, text_for("gui.tab.results"))
        self.output_tabs.addTab(self.console_pane, text_for("gui.tab.console"))
        for area in (self.project, self.scope, self.build, self.editor, self.c_editor, self.coverage, self.reports, operations,
                     self.tree,
                     self.results, self.console_pane, self.trace):
            theme.apply_spacing(area)
            for view in area.findChildren(QAbstractScrollArea):
                if not isinstance(view, QHeaderView):
                    view.setMinimumHeight(theme.TARGET)  # it scrolls, so a small window may make it small

    def _make_actions(self) -> None:
        self.actions_by_name: dict[str, QAction] = {}
        for name, handler in (
            ("run", self.run_tests), ("cancel", self.cancel), ("build", self.start_build),
            ("coverage", lambda: self._show(self.coverage)), ("report", self.coverage.open_report),
            ("generate_report", self.generate_report),
            ("theme", self._toggle_theme), ("home", lambda: self._show(self.start_page)),
            ("open", self._open), ("quit", self.close),
            ("next_problem", lambda: self.step_problem(1)), ("previous_problem", lambda: self.step_problem(-1)),
            ("focus_tree", self._focus_tree), ("focus_work", self._focus_work), ("focus_output", self._focus_output),
            ("search", self._focus_search), ("reset_layout", self.reset_layout), ("shortcuts", self.show_shortcuts),
        ):
            self._action(name).triggered.connect(lambda _checked=False, call=handler: call())
        tools = self._action("all_tools")
        tools.setCheckable(True)
        tools.setChecked(True)
        tools.triggered.connect(self.show_all_tools)
        reduce = self._action("motion")
        reduce.setCheckable(True)
        reduce.setChecked(settings.flag("reduce_motion"))
        reduce.toggled.connect(motion.set_reduced)
        self._themes = QActionGroup(self)
        for choice in theme.PREFERENCES:
            action = QAction(text_for(f"gui.theme.{choice}"), self)
            action.setCheckable(True)
            action.setData(choice)
            action.setChecked(choice == theme.preference())
            self._themes.addAction(action)
        self._themes.triggered.connect(lambda action: self._set_theme(str(action.data())))

    def _action(self, name: str) -> QAction:
        action = QAction(text_for(f"gui.action.{name}"), self)
        keys = _KEYS.get(name, "")
        if keys:
            action.setShortcut(QKeySequence(keys))
        self.actions_by_name[name] = action
        return action

    def _place(self) -> None:
        self.pages = QStackedWidget()
        self.pages.addWidget(self.tabs)
        self.pages.addWidget(self.guide)
        self.setCentralWidget(self.pages)
        self.setCorner(Qt.Corner.BottomLeftCorner, Qt.DockWidgetArea.LeftDockWidgetArea)
        self.docks: dict[str, QDockWidget] = {}
        for name, widget, area in (("tree", self.tree, Qt.DockWidgetArea.LeftDockWidgetArea),
                                   ("output", self.output_tabs, Qt.DockWidgetArea.BottomDockWidgetArea)):
            dock = QDockWidget(text_for(f"gui.dock.{name}"), self)
            dock.setObjectName(f"dock-{name}")  # saveState finds docks by name
            dock.setWidget(widget)
            self.addDockWidget(area, dock)
            self.docks[name] = dock
        self.resizeDocks([self.docks["tree"]], [_DEFAULT[0] * 3 // 10], Qt.Orientation.Horizontal)
        self.resizeDocks([self.docks["output"]], [_DEFAULT[1] * 7 // 20], Qt.Orientation.Vertical)
        self._place_toolbar()
        self._place_menus()
        self._place_status()

    def _place_toolbar(self) -> None:
        bar = QToolBar(text_for("gui.toolbar.main"), self)
        bar.setObjectName("toolbar-main")
        bar.setMovable(False)
        bar.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.logo = QLabel()
        self.logo.setAccessibleName(text_for("gui.window.title"))
        name = theme.mark(QLabel(text_for("gui.window.title")), kind="heading")
        self.context = theme.mark(ElidedLabel(), mono=True)
        brand = QWidget()
        row = QHBoxLayout(brand)
        row.setContentsMargins(0, 0, theme.SPACE_3, 0)
        row.setSpacing(theme.SPACE_2)
        for label in (self.logo, name):
            row.addWidget(label)
        row.addWidget(self.context, 1)
        brand.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        bar.addWidget(brand)
        self.toolbar = bar
        for key in (*_TOOL_BUTTONS, "all_tools", "theme", "motion"):
            action = self.actions_by_name[key]
            tip = text_for(f"gui.action.{key}_tip")
            action.setToolTip(text_for("gui.action.tip", tip=tip, keys=_KEYS[key]) if key in _KEYS else tip)
            self._add_button(key)
        # The least used ones are their picture alone, so that every button is in sight at the smallest width.
        for key in ("theme", "motion"):
            quiet = bar.widgetForAction(self.actions_by_name[key])
            assert isinstance(quiet, QToolButton)
            quiet.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        self.addToolBar(bar)
        # A toolbar button drawn over its own shortcut would hide the toolbar for good: it cannot be closed.
        bar.toggleViewAction().setEnabled(False)
        self._draw_icons()

    def _add_button(self, key: str, before: str = "") -> None:
        action = self.actions_by_name[key]
        if before:
            self.toolbar.insertAction(self.actions_by_name[before], action)
        else:
            self.toolbar.addAction(action)
        button = self.toolbar.widgetForAction(action)
        button.setMinimumHeight(theme.TARGET - theme.SPACE_2)
        button.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        if key == "run":
            theme.mark(button, primary=True)

    def _place_menus(self) -> None:
        named = self.actions_by_name
        for title, entries in (
            ("file", ("open", "home", "", "generate_report", "report", "", "quit")),
            ("run", ("run", "cancel", "build", "", "next_problem", "previous_problem")),
            ("view", ()),
            ("help", ("shortcuts",)),
        ):
            menu = self.menuBar().addMenu(text_for(f"gui.menu.{title}"))
            for entry in entries:
                menu.addAction(named[entry]) if entry else menu.addSeparator()
            if title == "view":
                menu.addAction(named["all_tools"])
                for dock in self.docks.values():
                    menu.addAction(dock.toggleViewAction())
                menu.addSeparator()
                for entry in ("focus_tree", "focus_work", "focus_output", "search", "coverage"):
                    menu.addAction(named[entry])
                menu.addSeparator()
                menu.addMenu(text_for("gui.menu.theme")).addActions(self._themes.actions())
                menu.addAction(named["motion"])
                menu.addAction(named["reset_layout"])

    def _place_status(self) -> None:
        bar = self.statusBar()
        self.chip = RunChip()
        self.chip.set_state("idle")
        self.said = ElidedLabel()
        self.run_bar = theme.mark(QProgressBar(), thin=True)
        self.run_bar.setTextVisible(False)
        self.run_bar.setFixedWidth(200)
        self.run_bar.setAccessibleName(text_for("gui.status.progress"))
        self.run_bar.hide()
        self.environment = theme.mark(QLabel(), mono=True, tone="muted")
        self.environment.setTextFormat(Qt.TextFormat.PlainText)
        bar.addWidget(self.chip)
        bar.addWidget(self.said, 1)
        bar.addPermanentWidget(self.run_bar)
        bar.addPermanentWidget(self.environment)
        self.toasts = ToastHost(self)

    def _connect(self) -> None:
        self.operations.currentTextChanged.connect(self._select)
        self.run_button.clicked.connect(self._run)
        self.tabs.currentChanged.connect(lambda _index: self.scope.update_save())
        self.project.changed.connect(self._project_changed)
        self.scope.analysis_loaded.connect(self._analysis_loaded)
        self.tree.edit_requested.connect(self._edit_cases)
        self.editor.saved.connect(self._cases_saved)
        self.c_editor.saved.connect(self._source_saved)
        self.editor.save_failed.connect(self._show_editor)
        for show in (self.results.show_tree, self.coverage.show_tree, self.run_view.show_tree,
                     self.reports.show_tree, self.trace.show_tree):
            self.tree.loaded.connect(show)
        self.tree.loaded.connect(lambda _tree: self._refresh())
        self.tree.load_changed.connect(self._refresh_actions)
        self.coverage.unit_changed.connect(self._refresh_actions)
        self.coverage.generate.clicked.connect(lambda _checked: self.generate_report())
        self.tree.view.selectionModel().selectionChanged.connect(lambda *_: self._refresh_actions())
        self.tree.run_started.connect(self._run_started)
        self.tree.progressed.connect(self._run_progressed)
        self.tree.test_finished.connect(self.run_view.add_result)
        self.tree.run_finished.connect(self._run_finished)
        self.tree.refused.connect(self._run_refused)
        self.tree.cancel_button.clicked.connect(self._cancelling)
        self.build.build_started.connect(self._build_started)
        self.build.build_finished.connect(self._build_ended)
        for field in self.build.fields.values():
            field.textChanged.connect(self._refresh_actions)
        self.run_view.run_requested.connect(self.run_tests)
        self.run_view.cancel_requested.connect(self.cancel)
        self.run_view.problems_requested.connect(self.show_failures)
        self.run_view.result_chosen.connect(self._show_result)
        self.trace.result_requested.connect(
            lambda environment, unit, test: self._show_result(FinishedTest(environment, unit, test, ""))
        )
        self.start_page.step_chosen.connect(self._open_step)
        self.toasts.said.connect(self._remember)
        self.guide.changed.connect(self._refresh_actions)
        self.guide.output_requested.connect(self.show_run_output)

    # -- layout and looks -----------------------------------------------------

    def _restore_layout(self) -> None:
        saved = settings.store()
        geometry, state = saved.value("layout/geometry"), saved.value("layout/state")
        try:
            if geometry is not None:
                self.restoreGeometry(geometry)
            if state is not None and not self.restoreState(state, _LAYOUT_VERSION):
                self.reset_layout()
        except TypeError:  # the settings file was edited by hand and holds something else
            self.reset_layout()

    def show_all_tools(self, on: bool) -> bool:
        """Show every panel, or the guided page alone; ``False`` when unsaved work keeps the window as it is."""
        if on != self.all_tools:
            leaving = (self.editor.confirm_leave() and self.c_editor.confirm_leave()) if self.all_tools \
                else self.guide.confirm_leave()
            if leaving:
                self._arrange(on)
                settings.store().setValue("all_tools", str(on).lower())
                if on:
                    self.editor.reload()  # the guided page may have saved to the same file
                else:
                    self.guide.adopt()
        self.actions_by_name["all_tools"].setChecked(self.all_tools)
        return self.all_tools == on

    def _arrange(self, all_tools: bool) -> None:
        if not all_tools:
            self._tools_layout = self.saveState(_LAYOUT_VERSION)
        self.all_tools = all_tools
        for key in _TOOL_BUTTONS:
            self._add_button(key, before="all_tools") if all_tools else self.toolbar.removeAction(self.actions_by_name[key])
        for key in _WITH_ALL_TOOLS:
            self.actions_by_name[key].setVisible(all_tools)
        for dock in self.docks.values():
            dock.toggleViewAction().setVisible(all_tools)
            dock.setVisible(all_tools)
        if all_tools:
            self.restoreState(self._tools_layout, _LAYOUT_VERSION)
        self.pages.setCurrentWidget(self.tabs if all_tools else self.guide)
        self.tree.confirm_stubs = self.tree.ask_stubs if all_tools else lambda _units: True
        self.actions_by_name["all_tools"].setChecked(all_tools)
        self._refresh_actions()

    def _open(self) -> None:
        self.project.choose_open() if self.all_tools else self.guide.choose_folder()

    def reset_layout(self) -> None:
        self.restoreState(self._default_layout, _LAYOUT_VERSION)

    def _save_layout(self) -> None:
        saved = settings.store()
        saved.setValue("layout/geometry", self.saveGeometry())
        saved.setValue("layout/state", self.saveState(_LAYOUT_VERSION) if self.all_tools else self._tools_layout)

    def changeEvent(self, event: QEvent) -> None:
        super().changeEvent(event)
        if event.type() == QEvent.Type.PaletteChange and hasattr(self, "toolbar"):
            self._draw_icons()

    def _draw_icons(self) -> None:
        self.logo.setPixmap(icons.logo())
        for key in (*_TOOL_BUTTONS, "report", "all_tools", "theme", "motion", "home"):
            drawn = "report" if key == "generate_report" else key
            self.actions_by_name[key].setIcon(icons.icon(drawn, on_accent=key == "run"))

    def _set_theme(self, choice: str) -> None:
        theme.set_preference(QApplication.instance(), choice)
        for action in self._themes.actions():
            action.setChecked(action.data() == choice)

    def _toggle_theme(self) -> None:
        self._set_theme("light" if theme.current() is theme.DARK else "dark")

    def show_shortcuts(self) -> None:
        self.shortcuts_dialog().exec()

    def shortcuts_dialog(self) -> QDialog:
        dialog = QDialog(self)
        dialog.setWindowTitle(text_for("gui.action.shortcuts"))
        names = [name for name in _KEYS if self.actions_by_name[name].isVisible()]
        table = QTableWidget(len(names), 2)
        table.setTabKeyNavigation(False)
        table.setAccessibleName(text_for("gui.action.shortcuts"))
        table.setHorizontalHeaderLabels([text_for("gui.shortcuts.key"), text_for("gui.shortcuts.action")])
        table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        table.verticalHeader().setVisible(False)
        table.horizontalHeader().setStretchLastSection(True)
        for row, name in enumerate(names):
            action = self.actions_by_name[name]
            table.setItem(row, 0, QTableWidgetItem(action.shortcut().toString(QKeySequence.SequenceFormat.NativeText)))
            table.setItem(row, 1, QTableWidgetItem(action.text()))
        table.resizeRowsToContents()
        close = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        close.rejected.connect(dialog.reject)
        layout = QVBoxLayout(dialog)
        layout.addWidget(table)
        layout.addWidget(close)
        dialog.resize(_MINIMUM[0] // 2, _MINIMUM[1] * 3 // 4)
        return dialog

    # -- what the panels say --------------------------------------------------

    def _project_changed(self) -> None:
        session = self.project.session
        names = sorted(session.ticked) or [str(entry["name"]) for entry in self.project.entries]
        self.context.setText(
            text_for("gui.context.open", project=session.name, environments=", ".join(names) or "-")
            if session.is_open else text_for("gui.context.none")
        )
        self.context.setToolTip(session.root)
        self.environment.setText(self._describe_environment(names))
        moved, entries = session.root != self._shown_root, list(self.project.entries)
        if moved:
            self._finished_build = ""
            self.run_view.show_tree(None)
            self.trace.show_tree(None)
            if not self.tree.running and self.tree.tree is not None:
                self.tree.forget()  # running it now would run the project before
            self.toasts.clear()  # they, and the state, speak of the project before
            if self._shown_root:  # so does the analysis, unless it was chosen with no project open
                self.tree.analysis.clear()
                self.scope.forget()
            self.scope.show_navigation()  # its files are read from the open project
            if not self.tree.running and not self.build.running:
                self.chip.set_state("idle")
        if moved or entries != self._shown_environments:
            self._shown_root, self._shown_environments = session.root, entries
            if not self.tree.running:  # the run loads the tree again when it ends
                self.tree.load_async()
        self._refresh()

    def _describe_environment(self, names: list[str]) -> str:
        if len(names) > 1:
            return text_for("gui.status.environments", count=len(names))
        entry = next((e for e in self.project.entries if e["name"] in names), None)
        details = entry["environment"] if entry else None
        if not isinstance(details, dict):
            return text_for("gui.status.no_environment")
        return text_for(
            "gui.status.environment", name=names[0],
            **{key: str(details[key]) for key in ("target", "toolchain", "coverage", "framework")},
        )

    def _refresh(self) -> None:
        """Bring the start page and the actions up to date with what the panels hold now."""
        tree = self.tree.tree
        node = tree.node if tree is not None else None
        self.start_page.show_facts(Facts(
            project=self.project.session.name,
            environments=len(self.project.entries),
            unusable=sum(1 for entry in self.project.entries if entry["problem"]),
            units=sum(1 for n in node.walk() if n.kind == "unit") if node is not None else 0,
            counts=node.counts if node is not None else dict.fromkeys(OUTCOMES, 0),
            covered=node.covered if node is not None else 0,
            lines=node.total if node is not None else 0,
            build="running" if self.build.running else self._finished_build,
            running=self.tree.running,
        ))
        self._refresh_actions()

    def _refresh_actions(self) -> None:
        can_run = self.tree.tree is not None and not self.tree.running and not self.tree.loading
        self.actions_by_name["run"].setEnabled(can_run if self.all_tools else self.guide.can_run)
        self.run_view.set_can_run(can_run)
        self.actions_by_name["cancel"].setEnabled(
            (self.tree.running and not self.tree.cancelling) or self.build.running
            or self.tree.loading or self._process is not None
        )
        why = self._report_source()[1]
        said = text_for(f"gui.report.why.{why}") if why else ""
        tip = text_for("gui.action.tip", tip=text_for("gui.action.generate_report_tip"), keys=_KEYS["generate_report"])
        self.actions_by_name["generate_report"].setToolTip(f"{tip}\n{said}" if said else tip)
        self.actions_by_name["generate_report"].setEnabled(not why)
        self.coverage.generate.setEnabled(not why)
        self.coverage.why.setText(said)

    def _remember(self, text: str) -> None:
        text = " ".join(text.splitlines())
        self.said.setText(text)
        history = [text, *self.said.toolTip().split("\n")][:20]
        self.said.setToolTip("\n".join(line for line in history if line))

    # -- running --------------------------------------------------------------

    def run_tests(self) -> None:
        """Run the selected nodes, or the whole project when none is selected; the guided page runs its own test."""
        if not self.all_tools:
            self.guide.save_and_run()
        elif self.tree.selected_ids():
            self.tree.run()
        else:
            self.tree.run_all()

    def cancel(self) -> None:
        if self.tree.running:
            self.tree.cancel()
            self._cancelling()
        elif self.build.running:
            self.build.cancel()
            self.chip.set_state("cancelling")
        elif self.tree.loading:
            self.tree.cancel_load()
        else:
            self._stop_operation()

    # -- reports --------------------------------------------------------------

    def _report_source(self) -> tuple[Path | None, str]:
        """``(document to report, "")``, or ``(None, why a report cannot be generated now)``."""
        tree = self.tree.tree
        environment, unit = self.coverage.environment.currentText(), self.coverage.unit.currentText()
        if tree is None or not environment or not unit:
            return None, "no_unit"
        if self.tree.running:
            return None, "running"
        if self._process is not None or self.tree.loading:
            return None, "busy"
        return last_document(tree.root, tree.output, environment, unit)

    def generate_report(self) -> None:
        """Write the HTML report of the Coverage tab's unit from its last run, then open it."""
        document = self._report_source()[0] if self.tree.take_analysis() else None
        tree = self.tree.tree
        if document is None or tree is None:
            self._refresh_actions()
            return
        unit = self.coverage.unit.currentText()
        html = tree.output / self.coverage.environment.currentText() / "reports" / f"{unit_key(unit)}.html"
        html.unlink(missing_ok=True)  # an earlier report must never stand for this one
        root = self.project.session.root
        analysis = os.path.abspath(tree.analysis) if tree.analysis else ""
        self._start(
            report_argv(tree.root, analysis, unit, document, html),
            lambda ok: self._report_ended(ok, html, root),
        )

    def _report_ended(self, ok: bool, html: Path, root: str) -> None:
        output = [(text_for("gui.toast.report.show_output"), self.show_operations)]
        if not ok:
            html.unlink(missing_ok=True)  # a cancelled command can leave half a file
            if self._stopped:
                self.toasts.show(text_for("gui.toast.report.cancelled"), str(html), "timeout")
            else:
                self.toasts.show(text_for("gui.toast.report.failed"), str(html), "fail", output, lasting=True)
        elif root != self.project.session.root:  # the person has moved on; do not put another project in front
            self._remember(text_for("gui.toast.report.done") + f": {html}")
        elif QDesktopServices.openUrl(QUrl.fromLocalFile(str(html))):
            self.toasts.show(text_for("gui.toast.report.done"), str(html), "pass")
        else:
            self.toasts.show(text_for("gui.toast.report.done"),
                             text_for("gui.coverage.report_failed", path=str(html)), "fail", lasting=True)

    def show_operations(self) -> None:
        self.tabs.setCurrentIndex(self.tabs.count() - 1)  # Operations is the last tab

    def _cancelling(self) -> None:
        if self.tree.running:
            self.run_view.cancelling()
            self.chip.set_state("cancelling")
            self._refresh_actions()

    def _run_refused(self, why: str) -> None:
        if self.all_tools:  # the guided page says it itself
            self.toasts.show(
                text_for("gui.toast.refused"), "\n".join(_first_few(why.splitlines())), "fail",
                [(text_for("gui.toast.show_output"), self.show_run_output)], lasting=True,
            )

    def _run_started(self, total: int) -> None:
        self._run_of = self.project.session.root, self.project.session.name
        self.toasts.clear()  # they speak of the run before
        self.run_view.begin(total)
        if self.all_tools:
            self._show(self.run_view)
        self.chip.set_state("building")
        self.run_bar.setRange(0, max(total, 1))
        self.run_bar.setValue(0)
        self.run_bar.show()

    def _run_progressed(self, done: int, total: int, now: str) -> None:
        building = self.tree.progress is not None and self.tree.progress.building
        self.run_view.progress(done, total, now, building=building)
        self.run_bar.setRange(0, max(total, 1))
        self.run_bar.setValue(done)
        if not self.tree.cancelling:
            self.chip.set_state("building") if building else self.chip.set_state("running", done=done, total=total)
        if self.actions_by_name["run"].isEnabled():  # the first line only: walking a large tree for each one is slow
            self._refresh()

    def _run_finished(self, outcome: RunOutcome) -> None:
        self.run_bar.hide()
        self.run_view.finish(outcome)
        self._refresh()
        if not self.all_tools:  # the guided page shows the result itself
            self.chip.set_state("cancelled" if outcome.cancelled else "idle")
            return
        numbers = {**outcome.counts, "not_run": outcome.not_run}
        counts = ", ".join(text_for(f"gui.toast.count.{o}", count=n) for o, n in numbers.items() if n)
        told = text_for("gui.toast.run.counts", counts=counts or text_for("gui.toast.count.pass", count=0),
                        seconds=f"{outcome.seconds:.1f}")
        failures = (text_for("gui.toast.show_failures"), self.show_failures)
        output = (text_for("gui.toast.show_output"), self.show_run_output)
        failed = any(outcome.counts[o] for o in FAILED)
        root, name = self._run_of
        if root != self.project.session.root:  # nothing on screen may take these figures for the open project's
            self.run_view.show_tree(self.tree.tree)
            self.chip.set_state("idle")
            self.toasts.show(text_for("gui.toast.run.elsewhere", project=name), told,
                             "pass" if outcome.clean else "timeout" if outcome.cancelled else "fail",
                             lasting=not outcome.clean)
        elif outcome.cancelled:
            self.chip.set_state("cancelled")
            self.toasts.show(text_for("gui.toast.run.cancelled"), told, "timeout", [failures] if failed else [])
        elif outcome.clean:
            self.chip.set_state("finished")
            self.toasts.show(text_for("gui.toast.run.passed"), told, "pass")
        else:
            if missed := outcome.total - outcome.counts["pass"]:
                self.chip.set_state("failed", count=missed)
            elif outcome.unrun:
                self.chip.set_state("unrun", count=len(outcome.unrun))
            else:
                self.chip.set_state("unread", count=len(outcome.unread))
            if outcome.unrun:
                told += " " + text_for("gui.toast.run.unrun_units", units=", ".join(_first_few(outcome.unrun)))
            if outcome.unread:
                told += " " + text_for("gui.toast.run.unread_files", files=", ".join(_first_few(outcome.unread)))
            title = "unrun" if outcome.unrun else "failed" if missed or not outcome.unread else "unread"
            self.toasts.show(
                text_for(f"gui.toast.run.{title}"), told, "fail",
                [*([failures] if failed else []), *([output] if outcome.unrun or outcome.unread or not failed else [])],
                lasting=True,
            )

    def start_build(self) -> None:
        """Build with the values on the Build tab; when some are missing, go there to fill them in."""
        ready = self.build.can_start()
        self._show(self.build)
        if ready:
            self.build.start()

    def _build_started(self) -> None:
        self._build_of = self.project.session.root, self.project.session.name
        if not self.tree.running:
            self.chip.set_state("building")
            self.run_bar.setRange(0, 0)  # the engine reports no build stages, so there is no figure to show
            self.run_bar.show()
        self._refresh()

    def _build_ended(self, ending: str, seconds: float) -> None:
        if not self.tree.running:
            self.run_bar.hide()
            state = {
                "done": "build_done", "cancelled": "cancelled", "tests_failed": "build_tests_failed",
            }.get(ending, "build_failed")
            self.chip.set_state(state)
        root, name = self._build_of
        here = root == self.project.session.root
        if here:
            self._finished_build = {"cancelled": ""}.get(ending, ending if ending in ("done", "tests_failed") else "failed")
        self._refresh()
        shown = [(text_for("gui.toast.show_build"), lambda: self._show(self.build))]
        if not here:  # nothing on screen may take this for a build of the open project
            if not self.tree.running:
                self.chip.set_state("idle")
            told = text_for(f"gui.toast.build.{'refused' if ending == 'crashed' else ending}")
            text = text_for("gui.toast.build.elsewhere_text", ending=told, seconds=f"{seconds:.1f}")
            tone = {"done": "pass", "cancelled": "timeout"}.get(ending, "fail")
            self.toasts.show(text_for("gui.toast.build.elsewhere", project=name), text, tone, shown, lasting=tone == "fail")
        elif ending == "done":
            text = text_for("gui.toast.build.done_text", seconds=f"{seconds:.1f}")
            self.toasts.show(text_for("gui.toast.build.done"), text, "pass", shown)
        elif ending == "cancelled":
            text = text_for("gui.toast.build.done_text", seconds=f"{seconds:.1f}")
            self.toasts.show(text_for("gui.toast.build.cancelled"), text, "timeout")
        elif ending == "tests_failed":
            text = text_for("gui.toast.build.tests_failed_text",
                            outcome=self.build.report.outcome if self.build.report else "", seconds=f"{seconds:.1f}")
            self.toasts.show(text_for("gui.toast.build.tests_failed"), text, "fail", shown, lasting=True)
        elif ending == "failed":
            found = [d for d in self.build.report.diagnostics if d.severity == "error"] if self.build.report else []
            row = self._first_error()
            first = self.build.report.diagnostics[row] if self.build.report is not None and row is not None else None
            if first is None or not first.file:
                text = text_for("gui.toast.build.failed_nowhere")
            else:
                # A file outside the project has a long path that a small message cannot hold.
                file = PurePath(first.file).name if PurePath(first.file).is_absolute() else first.file
                where = f"{file}:{first.line}" if first.line else file
                text = text_for("gui.toast.build.failed_text", errors=len(found), where=where)
                shown = [(text_for("gui.toast.show_first_error"), self.show_first_error)]
            self.toasts.show(text_for("gui.toast.build.failed"), text, "fail", shown, lasting=True)
        else:
            self.toasts.show(
                text_for("gui.toast.build.refused"), text_for("gui.toast.build.refused_text"), "fail", shown, lasting=True
            )

    # -- going places ---------------------------------------------------------

    def _show(self, panel: QWidget) -> None:
        """Bring ``panel`` to the front, wherever it lives."""
        if not self.show_all_tools(True):
            return
        for tabs in (self.tabs, self.output_tabs):
            if tabs.indexOf(panel) >= 0:
                tabs.setCurrentWidget(panel)
        if self.output_tabs.indexOf(panel) >= 0:
            self.docks["output"].show()
            self.docks["output"].raise_()

    def _open_step(self, step: str) -> None:
        if step == "report":
            self.coverage.open_report()
            return
        panels: dict[str, QWidget] = {"project": self.project, "scope": self.scope, "build": self.build,
                                      "run": self.run_view, "coverage": self.coverage}
        self._show(panels[step])

    def show_failures(self) -> None:
        self._show(self.results)
        self.results.select_first_failure()
        self.results.table.setFocus()

    def show_run_output(self) -> None:
        if not self.show_all_tools(True):
            return
        self.docks["tree"].show()
        self.docks["tree"].raise_()
        self.tree.lower_tabs.setCurrentWidget(self.tree.console)

    def _first_error(self) -> int | None:
        """The row of the first error that names a file, else of the first error."""
        diagnostics = self.build.report.diagnostics if self.build.report is not None else ()
        errors = [i for i, d in enumerate(diagnostics) if d.severity == "error"]
        return next((i for i in errors if diagnostics[i].file), errors[0] if errors else None)

    def show_first_error(self) -> None:
        self._show(self.build)
        row = self._first_error()
        if row is not None:
            self.build.table.setCurrentCell(row, 0)

    def _show_result(self, result: FinishedTest) -> None:
        if self.tree.running:  # Results still holds the run before
            self._remember(text_for("gui.toast.run.wait", test=result.test))
            return
        self._show(self.results)
        if not self.results.select_test(result.environment, result.unit, result.test):
            self.results.table.clearSelection()
            self._remember(text_for("gui.toast.run.no_row", test=result.test))

    def problems(self) -> list[tuple[str, int]]:
        """Every failed row of Results, then every error and warning of the last build: what F8 steps through."""
        failed = [("results", i) for i, row in enumerate(self.results.rows) if row.outcome in FAILED]
        diagnostics = self.build.report.diagnostics if self.build.report is not None else ()
        return failed + [("build", i) for i, d in enumerate(diagnostics) if d.severity != "note"]

    def step_problem(self, step: int) -> None:
        found = self.problems()
        if not found:
            return
        if self._last_problem in found:
            index = (found.index(self._last_problem) + step) % len(found)
        else:
            index = 0 if step > 0 else len(found) - 1
        self._last_problem = kind, row = found[index]
        panel = self.results if kind == "results" else self.build
        self._show(panel)
        panel.table.setCurrentCell(row, 0)

    def _focus_tree(self) -> None:
        self.docks["tree"].show()
        self.docks["tree"].raise_()
        self.tree.view.setFocus()

    def _focus_search(self) -> None:
        self._focus_tree()
        self.tree.match.setFocus()
        self.tree.match.selectAll()

    def _focus_work(self) -> None:
        self.tabs.tabBar().setFocus()

    def _focus_output(self) -> None:
        self.docks["output"].show()
        self.docks["output"].raise_()
        self.output_tabs.tabBar().setFocus()

    def _analysis_loaded(self, path: str) -> None:
        self.tree.analysis.setText(path)
        if not self.tree.running:  # the run loads the tree again when it ends
            self.tree.load_async()

    def _cases_saved(self) -> None:
        self.toasts.show(text_for("gui.toast.saved"), self.editor.heading.text(), "pass")
        if not self.tree.running:  # the run loads the tree again when it ends
            self.tree.load_async()

    def _source_saved(self, path: str) -> None:
        self.toasts.show(text_for("gui.toast.saved"), path, "pass")
        if not self.tree.running and self.tree.tree is not None:
            self.tree.load_async()

    def _unit_files(self) -> list[str]:
        tree = self.tree.tree
        return [n.unit for n in tree.node.walk() if n.kind == "unit"] if tree is not None else []

    def _show_editor(self) -> None:
        self._show(self.editor)

    def _edit_cases(self, node: Node) -> None:
        tree = self.tree.tree
        if tree is None:
            return
        if node.kind == "case" and not node.file.endswith(".tests"):  # written by hand, in the harness
            if self.c_editor.open_path(Path(tree.root) / node.source_file, node.source_line):
                self._show(self.c_editor)
            return
        if node.kind == "case":
            function = find_node(tree.node, node.id.rsplit("/case:", 1)[0])
            if function is None:
                return
            opened = self.editor.open_function(tree, node.unit, function.name, node.file, node.test_id)
        else:
            file = next((child.file for child in node.children if child.file.endswith(".tests")), "")
            opened = self.editor.open_function(tree, node.unit, node.name, file)
        if opened:
            self._show(self.editor)

    def current_operation(self) -> Operation | None:
        item = self.operations.currentItem()
        return self._catalogue.get(item.text()) if item is not None else None

    def values(self) -> dict[str, str | bool]:
        """What is typed into the form, keyed by argument name."""
        out: dict[str, str | bool] = {}
        for name, field in self._fields.items():
            out[name] = field.isChecked() if isinstance(field, QCheckBox) else field.text()
        return out

    def refresh_command(self) -> None:
        operation = self.current_operation()
        if operation is None:
            self.command.clear()
            self.run_button.setEnabled(False)
            return
        self.command.setText(show_command(build_argv(operation, self.values())))
        missing = missing_required(operation, self.values())
        self.run_button.setEnabled(not missing and self._process is None)
        self.run_button.setToolTip(
            text_for("gui.run.missing", names=", ".join(missing)) if missing else ""
        )

    def _select(self, name: str) -> None:
        while self.form.rowCount():
            self.form.removeRow(0)
        self._fields = {}
        if not name:
            return
        operation = self._catalogue.get(name)
        self.summary.setText(operation.summary)
        for argument in operation.arguments:
            label = argument.name + (" *" if argument.required else "")
            field: QLineEdit | QCheckBox
            if argument.kind == "flag":
                field = QCheckBox()
                field.toggled.connect(self.refresh_command)
            else:
                field = QLineEdit()
                field.setPlaceholderText(argument.help)
                field.textChanged.connect(self.refresh_command)
            field.setAccessibleName(argument.name)
            self._fields[argument.name] = field
            self.form.addRow(label, field)
        self.refresh_command()

    def _run(self) -> None:
        operation = self.current_operation()
        if operation is None or self._process is not None:
            return
        self._start(build_argv(operation, self.values()))

    def _start(self, argv: list[str], done: Callable[[bool], None] | None = None) -> None:
        """Run one command in the Operations console; ``done`` hears whether it succeeded."""
        program, arguments = process_command(argv)
        self.console.appendPlainText("$ " + show_command(argv))
        self._entry = LOG.begin(argv, os.getcwd())
        process = QProcess(self)
        process.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        process.readyReadStandardOutput.connect(self._read_output)
        process.finished.connect(self._finished)
        process.errorOccurred.connect(self._failed)
        ask_for_error_fields(process)
        self._reader, self._partial = ErrorReader(), ""
        self._process, self._done, self._stopped = process, done, False
        self.run_button.setEnabled(False)
        self._busy(True)  # before start: a failure to start is reported from inside it
        self._refresh_actions()
        process.start(program, arguments)

    def _busy(self, on: bool) -> None:
        """The status bar while an Operations command runs; it does not move when less motion is asked for."""
        if self.tree.running or self.build.running:
            return  # they own the bar
        self.run_bar.setRange(0, 1 if motion.reduced() else 0)
        self.run_bar.setValue(0)
        self.run_bar.setVisible(on)

    def _read_output(self, last: bool = False) -> None:
        if self._process is not None:
            data = bytes(self._process.readAllStandardOutput().data())
            lines = (self._partial + data.decode("utf-8", errors="replace")).split("\n")
            self._partial = "" if last else lines.pop()
            shown = [kept for line in lines if (kept := self._reader.feed(line.rstrip("\r"))) is not None]
            if text := "\n".join(shown).rstrip("\n"):
                self.console.appendPlainText(text)

    def _open_location(self, found: BuildDiagnostic) -> None:
        self._show(self.results)
        root = str(self.values().get("--root") or self.project.session.root)
        show_source(self.results.source, root, found.file, found.line)

    def _stop_operation(self) -> None:
        """Stop the Operations tab's command, and what it started, and wait."""
        if self._process is not None:
            process = self._process
            self._stopped = True
            self._record(cancelled_outcome())
            kill_process_tree(process.processId())
            process.kill()
            process.waitForFinished(5000)

    def _record(self, outcome: str) -> None:
        if self._entry is not None:
            LOG.finish(self._entry, outcome)

    def closeEvent(self, event: QCloseEvent) -> None:
        # Asked first: a cancelled close must not have stopped a run.
        if not (self.guide.confirm_leave() and self.editor.confirm_leave() and self.c_editor.confirm_leave()):
            event.ignore()
            return
        self.tree.stop()
        self.build.stop()
        self.trace.stop()
        self.guide.stop()
        self._stop_operation()
        self.coverage.stop()
        self.reports.stop()
        self._save_layout()
        super().closeEvent(event)

    def _failed(self, error: QProcess.ProcessError) -> None:
        """A command that could not start never finishes, so the window clears its own state here."""
        if error != QProcess.ProcessError.FailedToStart or self._process is None:
            return
        self._record(failed_outcome())
        self.console.appendPlainText(explain_fields({"category": "internal", "message": self._process.errorString()}))
        self._process.deleteLater()
        self._process = None
        self._ended(False)

    def _finished(self, code: int, status: QProcess.ExitStatus) -> None:
        self._read_output(last=True)
        self._record(exit_outcome(code, crashed=status == QProcess.ExitStatus.CrashExit))
        if explanation := self._reader.finish():
            self.console.appendPlainText(explanation)
        self.console.appendPlainText(ended(code))
        if self._process is not None:
            self._process.deleteLater()
        self._process = None
        self._ended(code == 0 and status == QProcess.ExitStatus.NormalExit and not self._stopped)

    def _ended(self, ok: bool) -> None:
        done, self._done = self._done, None
        self.refresh_command()
        self._busy(False)
        self._refresh_actions()
        if done is not None:
            done(ok)

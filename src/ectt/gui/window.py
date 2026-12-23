"""The application shell: operation list, argument form, command line, console.

Needs PySide6 (the optional ``gui`` extra). Running an operation starts the
engine's own command line in a separate process, so the interface stays
responsive and the console shows exactly what a terminal would (TOOL-UIX-010).
"""

from __future__ import annotations

import os

from PySide6.QtCore import QProcess, Qt
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QCheckBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QMainWindow,
    QPlainTextEdit,
    QPushButton,
    QSplitter,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from ectt.api.catalogue import Catalogue, Operation, default_catalogue
from ectt.core.text import message as text_for
from ectt.gui import theme
from ectt.gui.buildpanel import BuildPanel
from ectt.gui.caseeditorpanel import CaseEditorPanel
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
from ectt.gui.coveragepanel import CoveragePanel
from ectt.gui.projectpanel import ProjectPanel
from ectt.gui.resultspanel import ResultsPanel
from ectt.gui.scopepanel import ScopePanel
from ectt.gui.treepanel import TreePanel
from ectt.rep.tree import Node, find_node

__all__ = ["MainWindow"]


class MainWindow(QMainWindow):
    """One window: pick an operation, fill its arguments, run it, read the output."""

    def __init__(self, catalogue: Catalogue | None = None) -> None:
        super().__init__()
        self._catalogue = catalogue if catalogue is not None else default_catalogue()
        self._fields: dict[str, QLineEdit | QCheckBox] = {}
        self._process: QProcess | None = None
        self._entry: LogEntry | None = None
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
        self.project = ProjectPanel()
        tabs = QTabWidget()
        tabs.addTab(self.project, text_for("gui.tab.project"))
        self.scope = ScopePanel(self.project.session)
        tabs.addTab(self.scope, text_for("gui.tab.scope"))
        self.build = BuildPanel()
        tabs.addTab(self.build, text_for("gui.tab.build"))
        self.tree = TreePanel(self.project.session)
        tabs.addTab(self.tree, text_for("gui.tab.tree"))
        self.editor = CaseEditorPanel()
        tabs.addTab(self.editor, text_for("gui.tab.cases"))
        self.tree.edit_requested.connect(self._edit_cases)
        self.editor.saved.connect(self.tree.load)
        self.editor.save_failed.connect(self._show_editor)
        self.results = ResultsPanel()
        tabs.addTab(self.results, text_for("gui.tab.results"))
        self.tree.loaded.connect(self.results.show_tree)
        self.coverage = CoveragePanel()
        tabs.addTab(self.coverage, text_for("gui.tab.coverage"))
        self.tree.loaded.connect(self.coverage.show_tree)
        self.console_pane = ConsolePane()
        tabs.addTab(self.console_pane, text_for("gui.tab.console"))
        tabs.addTab(split, text_for("gui.tab.operations"))
        self.tabs = tabs
        tabs.currentChanged.connect(lambda _index: self.scope.update_save())
        self.setCentralWidget(tabs)
        theme.apply_spacing(tabs)

        self.operations.currentTextChanged.connect(self._select)
        self.run_button.clicked.connect(self._run)

    def _show_editor(self) -> None:
        self.tabs.setCurrentWidget(self.editor)

    def _edit_cases(self, node: Node) -> None:
        tree = self.tree.tree
        if tree is None:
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
            self.tabs.setCurrentWidget(self.editor)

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
        argv = build_argv(operation, self.values())
        program, arguments = process_command(argv)
        self.console.appendPlainText("$ " + show_command(argv))
        self._entry = LOG.begin(argv, os.getcwd())
        process = QProcess(self)
        process.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        process.readyReadStandardOutput.connect(self._read_output)
        process.finished.connect(self._finished)
        process.errorOccurred.connect(self._failed)
        self._process = process
        self.run_button.setEnabled(False)
        process.start(program, arguments)

    def _read_output(self) -> None:
        if self._process is not None:
            data = bytes(self._process.readAllStandardOutput().data())
            self.console.appendPlainText(data.decode("utf-8", errors="replace").rstrip("\n"))

    def _stop_operation(self) -> None:
        """Stop the Operations tab's command, and what it started, and wait."""
        if self._process is not None:
            process = self._process
            self._record(cancelled_outcome())
            kill_process_tree(process.processId())
            process.kill()
            process.waitForFinished(5000)

    def _record(self, outcome: str) -> None:
        if self._entry is not None:
            LOG.finish(self._entry, outcome)

    def closeEvent(self, event: QCloseEvent) -> None:
        # Asked first: a cancelled close must not have stopped a run.
        if not self.editor.confirm_leave():
            event.ignore()
            return
        self.tree.stop()
        self.build.stop()
        self._stop_operation()
        super().closeEvent(event)

    def _failed(self, error: QProcess.ProcessError) -> None:
        """A command that could not start never finishes, so the window clears its own state here."""
        if error != QProcess.ProcessError.FailedToStart or self._process is None:
            return
        self._record(failed_outcome())
        self.console.appendPlainText(self._process.errorString())
        self._process.deleteLater()
        self._process = None
        self.refresh_command()

    def _finished(self, code: int, status: QProcess.ExitStatus) -> None:
        self._read_output()
        self._record(exit_outcome(code, crashed=status == QProcess.ExitStatus.CrashExit))
        self.console.appendPlainText(text_for("gui.exit", code=code))
        if self._process is not None:
            self._process.deleteLater()
        self._process = None
        self.refresh_command()

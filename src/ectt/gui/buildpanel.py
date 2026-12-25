"""The Build tab: run ``build-run``, show that it is running, list the diagnostics, open the line.

Needs PySide6 (the optional ``gui`` extra). The rules live in ``ectt.gui.build``. The engine reports
no intermediate progress, so the bar is indeterminate and the elapsed time counts up.
"""

from __future__ import annotations

import os

from PySide6.QtCore import QElapsedTimer, QProcess, Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLineEdit,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ectt.api.catalogue import default_catalogue
from ectt.bld.diagnostics import BuildDiagnostic
from ectt.core.text import message as text_for
from ectt.gui import consolelinks, theme
from ectt.gui.build import (
    BuildReport,
    build_command,
    missing_fields,
    parse_report,
    source_excerpt,
)
from ectt.gui.commandline import kill_process_tree, process_command, show_command
from ectt.gui.commandlog import (
    LOG,
    LogEntry,
    cancelled_outcome,
    exit_outcome,
    failed_outcome,
)
from ectt.gui.errors import ask_for_error_fields, explain, explain_fields
from ectt.gui.feedback import MessageLabel
from ectt.gui.resultspanel import show_source
from ectt.gui.sourceview import SourceView

__all__ = ["BuildPanel"]


class BuildPanel(QWidget):
    build_started = Signal()
    #: A build ended: "done", "failed", "cancelled", "refused" or "crashed", and the seconds it took.
    build_finished = Signal(str, float)

    def __init__(self) -> None:
        super().__init__()
        self.fields: dict[str, QLineEdit] = {}
        self.report: BuildReport | None = None
        self._process: QProcess | None = None
        self._entry: LogEntry | None = None
        self._root = ""
        self._cancel_requested = False
        self._clock = QElapsedTimer()
        self._tick = QTimer(self)
        self._tick.setInterval(500)
        self._tick.timeout.connect(self._show_elapsed)

        fields = QWidget()
        form = QFormLayout(fields)
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        for argument in default_catalogue().get("build-run").arguments:
            field = QLineEdit()
            field.setPlaceholderText(argument.help)
            field.setAccessibleName(argument.name)
            field.textChanged.connect(self.update_buttons)
            self.fields[argument.name] = field
            form.addRow(argument.name + (" *" if argument.required else ""), field)

        self.build_button = theme.primary(QPushButton(text_for("gui.build.run")))
        self.build_button.clicked.connect(self.start)
        self.cancel_button = QPushButton(text_for("gui.build.cancel"))
        self.cancel_button.clicked.connect(self.cancel)
        self.cancel_button.setMinimumHeight(theme.TARGET)
        self.busy = QProgressBar()
        self.busy.setRange(0, 0)
        self.busy.hide()
        self.status = MessageLabel()
        row = QHBoxLayout()
        for widget in (self.build_button, self.cancel_button, self.busy):
            row.addWidget(widget)
        row.addStretch(1)

        self.table = QTableWidget(0, 3)
        self.table.setTabKeyNavigation(False)  # Tab goes on to the next control; the arrow keys move in the table
        self.table.setAccessibleName(text_for("gui.build.table"))
        self.table.setHorizontalHeaderLabels(
            [text_for("gui.build.severity"), text_for("gui.build.location"), text_for("gui.build.message")]
        )
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.table.setColumnWidth(0, 2 * theme.TARGET)
        self.table.setColumnWidth(1, 4 * theme.TARGET)
        self.table.setWordWrap(False)
        self.table.setTextElideMode(Qt.TextElideMode.ElideMiddle)  # the end of a location is its line
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.cellActivated.connect(lambda row, _column: self.open_diagnostic(row))
        self.table.cellClicked.connect(lambda row, _column: self.open_diagnostic(row))
        self.table.currentCellChanged.connect(lambda row, *_rest: self.open_diagnostic(row))  # keyboard
        self.source = SourceView()
        self.source.setAccessibleName(text_for("gui.build.source"))
        self.output = QPlainTextEdit()
        consolelinks.attach(self.output, self._open_location)
        self.output.setReadOnly(True)
        self.output.setAccessibleName(text_for("gui.build.output"))

        # The form scrolls and the Build button does not, so the button is in sight in a small window too.
        scroll = QScrollArea()
        scroll.setWidget(fields)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        request = QWidget()
        request.setProperty("own_spacing", True)
        left = QVBoxLayout(request)
        left.setSpacing(theme.SPACE_2)
        left.setContentsMargins(0, 0, 0, 0)
        left.addWidget(scroll, 1)
        left.addLayout(row)
        left.addWidget(self.status)
        found = QSplitter(Qt.Orientation.Vertical)
        for pane in (self.table, self.source, self.output):
            found.addWidget(pane)
        split = QSplitter(Qt.Orientation.Horizontal)
        split.addWidget(request)
        split.addWidget(found)
        split.setStretchFactor(0, 2)
        split.setStretchFactor(1, 3)
        layout = QVBoxLayout(self)
        layout.addWidget(split, 1)
        self.update_buttons()

    def values(self) -> dict[str, str | bool]:
        return {name: field.text() for name, field in self.fields.items()}

    @property
    def running(self) -> bool:
        return self._process is not None

    def can_start(self) -> bool:
        return not self.running and not missing_fields(self.values())

    def update_buttons(self) -> None:
        running = self._process is not None
        self.build_button.setEnabled(not running and not missing_fields(self.values()))
        self.cancel_button.setEnabled(running)

    def start(self) -> None:
        if self._process is not None or missing_fields(self.values()):
            return
        argv = build_command(self.values())
        program, arguments = process_command(argv)
        self._root = self.fields["--root"].text().strip()
        self.report = None
        self._cancel_requested = False
        self.table.setRowCount(0)
        self.source.clear()
        self.output.setPlainText("$ " + show_command(argv))
        self._entry = LOG.begin(argv, os.getcwd())
        process = QProcess(self)
        ask_for_error_fields(process)
        process.finished.connect(self._finished)
        process.errorOccurred.connect(self._failed)
        self._process = process
        self.busy.show()
        self._clock.start()
        self.build_started.emit()
        self._tick.start()
        self._show_elapsed()
        self.update_buttons()
        process.start(program, arguments)

    def cancel(self) -> None:
        if self._process is None:
            return
        self._cancel_requested = True
        self._record(cancelled_outcome())
        kill_process_tree(self._process.processId())  # gcc and the tests too, not only the command
        self._process.kill()

    def stop(self) -> None:
        """Cancel and wait: for a window that is closing."""
        if self._process is not None:
            process = self._process
            self.cancel()
            process.waitForFinished(5000)

    def _show_elapsed(self) -> None:
        self.status.setText(text_for("gui.build.running", seconds=int(self._clock.elapsed() / 1000)))

    def _record(self, outcome: str) -> None:
        if self._entry is not None:
            LOG.finish(self._entry, outcome)

    def _failed(self, error: QProcess.ProcessError) -> None:
        if error == QProcess.ProcessError.FailedToStart and self._process is not None:
            self._record(failed_outcome())
            message = self._process.errorString()
            self.output.appendPlainText(explain_fields({"category": "internal", "message": message}))
            self._finished(-1, QProcess.ExitStatus.CrashExit)

    def _finished(self, code: int, status: QProcess.ExitStatus) -> None:
        process = self._process
        if process is None:
            return
        self._record(exit_outcome(code, crashed=status == QProcess.ExitStatus.CrashExit and code != -1))
        out = bytes(process.readAllStandardOutput().data()).decode("utf-8", errors="replace")
        err = bytes(process.readAllStandardError().data()).decode("utf-8", errors="replace")
        process.deleteLater()
        self._process = None
        self._tick.stop()
        self.busy.hide()
        self.update_buttons()
        crashed = status == QProcess.ExitStatus.CrashExit and code != -1
        self.show_result(out, err, code, cancelled=self._cancel_requested, crashed=crashed)
        if self._cancel_requested:
            ending = "cancelled"
        elif self.report is None:
            ending = "crashed" if crashed else "refused"
        else:
            ending = {"build_failed": "failed", "pass": "done"}.get(self.report.outcome, "tests_failed")
        self.build_finished.emit(ending, self._clock.elapsed() / 1000)

    def show_result(
        self, out: str, err: str, code: int, *, cancelled: bool = False, crashed: bool = False
    ) -> None:
        """Fill the table and the output from a finished ``build-run``."""
        self.report = parse_report(out)
        self.table.setRowCount(0)
        said = explain(err.rstrip("\n"))
        if said:
            self.output.appendPlainText(said)
        if cancelled:
            self.status.setText(text_for("gui.build.cancelled"))
            return
        if self.report is None:
            key = "gui.build.crashed" if crashed else "gui.build.refused"
            self.status.setText(text_for(key))
            return
        self.output.appendPlainText("\n".join(self.report.raw))
        for diagnostic in self.report.diagnostics:
            self._add_row(diagnostic)
        key = "gui.build.failed" if self.report.outcome == "build_failed" else "gui.build.done"
        self.status.setText(text_for(key, outcome=self.report.outcome, count=len(self.report.diagnostics)))

    def _add_row(self, diagnostic: BuildDiagnostic) -> None:
        row = self.table.rowCount()
        self.table.insertRow(row)
        where = f"{diagnostic.file}:{diagnostic.line}" if diagnostic.line else diagnostic.file
        for column, text in enumerate((diagnostic.severity, where, diagnostic.message)):
            self.table.setItem(row, column, QTableWidgetItem(text))

    def _open_location(self, found: BuildDiagnostic) -> None:
        show_source(self.source, self._root, found.file, found.line)

    def open_diagnostic(self, row: int) -> bool:
        """Show the file of the diagnostic in ``row`` with its line highlighted."""
        if self.report is None or not 0 <= row < len(self.report.diagnostics):
            return False
        diagnostic = self.report.diagnostics[row]
        text, problem = source_excerpt(self._root, diagnostic)
        if problem:
            self.source.show_message(text_for(f"gui.build.{problem}", file=diagnostic.file))
            return False
        self.source.show_source(text, diagnostic.file, diagnostic.line or 0, diagnostic.column or 0)
        return True

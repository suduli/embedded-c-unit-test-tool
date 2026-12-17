"""The Build tab: run ``build-run``, show that it is running, list the diagnostics, open the line.

Needs PySide6 (the optional ``gui`` extra). The rules live in ``ectt.gui.build``. The engine reports
no intermediate progress, so the bar is indeterminate and the elapsed time counts up.
"""

from __future__ import annotations

import os

from PySide6.QtCore import QElapsedTimer, QProcess, Qt, QTimer
from PySide6.QtGui import QColor, QTextCursor, QTextFormat
from PySide6.QtWidgets import (
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from ectt.api.catalogue import default_catalogue
from ectt.bld.diagnostics import BuildDiagnostic
from ectt.core.text import message as text_for
from ectt.gui import theme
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

__all__ = ["BuildPanel"]


class BuildPanel(QWidget):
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

        form = QFormLayout()
        for argument in default_catalogue().get("build-run").arguments:
            field = QLineEdit()
            field.setPlaceholderText(argument.help)
            field.setAccessibleName(argument.name)
            field.textChanged.connect(self.update_buttons)
            self.fields[argument.name] = field
            form.addRow(argument.name + (" *" if argument.required else ""), field)

        self.build_button = QPushButton(text_for("gui.build.run"))
        self.build_button.clicked.connect(self.start)
        self.cancel_button = QPushButton(text_for("gui.build.cancel"))
        self.cancel_button.clicked.connect(self.cancel)
        self.busy = QProgressBar()
        self.busy.setRange(0, 0)
        self.busy.hide()
        self.status = QLabel("")
        self.status.setWordWrap(True)
        row = QHBoxLayout()
        for widget in (self.build_button, self.cancel_button, self.busy):
            row.addWidget(widget)

        self.table = QTableWidget(0, 3)
        self.table.setAccessibleName(text_for("gui.build.table"))
        self.table.setHorizontalHeaderLabels(
            [text_for("gui.build.severity"), text_for("gui.build.location"), text_for("gui.build.message")]
        )
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.cellActivated.connect(lambda row, _column: self.open_diagnostic(row))
        self.table.cellClicked.connect(lambda row, _column: self.open_diagnostic(row))
        self.table.currentCellChanged.connect(lambda row, *_rest: self.open_diagnostic(row))  # keyboard
        self.source = QPlainTextEdit()
        self.source.setReadOnly(True)
        self.source.setAccessibleName(text_for("gui.build.source"))
        self.output = QPlainTextEdit()
        self.output.setReadOnly(True)
        self.output.setAccessibleName(text_for("gui.build.output"))

        split = QSplitter(Qt.Orientation.Vertical)
        for pane in (self.table, self.source, self.output):
            split.addWidget(pane)
        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addLayout(row)
        layout.addWidget(self.status)
        layout.addWidget(split, 1)
        self.update_buttons()

    def values(self) -> dict[str, str | bool]:
        return {name: field.text() for name, field in self.fields.items()}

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
        process.finished.connect(self._finished)
        process.errorOccurred.connect(self._failed)
        self._process = process
        self.busy.show()
        self._clock.start()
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
        if error == QProcess.ProcessError.FailedToStart:
            self._record(failed_outcome())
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

    def show_result(
        self, out: str, err: str, code: int, *, cancelled: bool = False, crashed: bool = False
    ) -> None:
        """Fill the table and the output from a finished ``build-run``."""
        self.report = parse_report(out)
        self.table.setRowCount(0)
        if err.strip():
            self.output.appendPlainText(err.rstrip("\n"))
        if cancelled:
            self.status.setText(text_for("gui.build.cancelled"))
            return
        if self.report is None:
            key = "gui.build.crashed" if crashed else "gui.build.refused"
            self.status.setText(text_for(key, code=code))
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

    def open_diagnostic(self, row: int) -> bool:
        """Show the file of the diagnostic in ``row`` with its line highlighted."""
        if self.report is None or not 0 <= row < len(self.report.diagnostics):
            return False
        diagnostic = self.report.diagnostics[row]
        text, problem = source_excerpt(self._root, diagnostic)
        self.source.setExtraSelections([])
        if problem:
            self.source.setPlainText(text_for(f"gui.build.{problem}", file=diagnostic.file))
            return False
        self.source.setPlainText(text)
        if diagnostic.line:
            block = self.source.document().findBlockByNumber(diagnostic.line - 1)
            if block.isValid():
                cursor = QTextCursor(block)
                if diagnostic.column:
                    cursor.movePosition(
                        QTextCursor.MoveOperation.Right, QTextCursor.MoveMode.MoveAnchor,
                        min(diagnostic.column - 1, max(block.length() - 1, 0)),
                    )
                self.source.setTextCursor(cursor)
                self.source.centerCursor()
                mark = QTextEdit.ExtraSelection()
                mark.format.setBackground(QColor(theme.current().mark))
                mark.format.setForeground(QColor(theme.current().mark_text))
                mark.format.setProperty(QTextFormat.Property.FullWidthSelection, True)
                mark.cursor = QTextCursor(block)
                self.source.setExtraSelections([mark])
        return True

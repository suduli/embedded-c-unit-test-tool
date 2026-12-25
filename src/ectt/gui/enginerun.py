# implements: TOOL-UIX-370
"""Run engine commands one after another without blocking the window."""

from __future__ import annotations

import json
import os

from PySide6.QtCore import QObject, QProcess, QProcessEnvironment, Signal

from ectt.cli.errors import ERROR_FIELDS_ENV
from ectt.gui.commandline import kill_process_tree, process_command
from ectt.gui.commandlog import (
    LOG,
    LogEntry,
    cancelled_outcome,
    exit_outcome,
    failed_outcome,
)
from ectt.gui.engine import EngineResult
from ectt.gui.errors import explain, explain_fields

__all__ = ["EngineRun"]


class EngineRun(QObject):
    """``done`` gives one result per command, stopping at the first refusal, or ``None`` when cancelled."""

    stepped = Signal(int)  # the number of the command being run, from 0
    done = Signal(object)

    def __init__(self, commands: list[list[str]], parent: QObject) -> None:
        super().__init__(parent)
        self._commands = commands
        self._results: list[EngineResult] = []
        self._process: QProcess | None = None
        self._entry: LogEntry | None = None

    def start(self) -> None:
        argv = self._commands[len(self._results)]
        self.stepped.emit(len(self._results))
        self._entry = LOG.begin(argv, os.getcwd())
        process = self._process = QProcess(self)
        environment = QProcessEnvironment.systemEnvironment()
        environment.insert("PYTHONIOENCODING", "utf-8")  # a pipe otherwise takes the locale's code page on Windows
        environment.insert(ERROR_FIELDS_ENV, "1")
        process.setProcessEnvironment(environment)
        process.finished.connect(self._finished)
        process.errorOccurred.connect(self._failed)
        process.start(*process_command(argv))

    def cancel(self, wait: bool = False) -> None:
        """Stop the command and everything it started; ``done`` follows with ``None``."""
        process, self._process = self._process, None
        if process is None:
            return
        process.finished.disconnect()
        process.errorOccurred.disconnect()
        if self._entry is not None:
            LOG.finish(self._entry, cancelled_outcome())
        kill_process_tree(process.processId())
        process.kill()
        if wait:
            process.waitForFinished(5000)
        self.done.emit(None)

    def _failed(self, error: QProcess.ProcessError) -> None:
        if error != QProcess.ProcessError.FailedToStart or self._process is None:
            return
        problem, self._process = explain_fields({"category": "internal", "message": self._process.errorString()}), None
        if self._entry is not None:
            LOG.finish(self._entry, failed_outcome())
        self.done.emit([*self._results, EngineResult(-1, None, problem)])

    def _finished(self, code: int, status: QProcess.ExitStatus) -> None:
        process, self._process = self._process, None
        if process is None:
            return
        if self._entry is not None:
            LOG.finish(self._entry, exit_outcome(code, crashed=status == QProcess.ExitStatus.CrashExit))
        out = bytes(process.readAllStandardOutput().data()).decode("utf-8", errors="replace")
        err = bytes(process.readAllStandardError().data()).decode("utf-8", errors="replace")
        process.deleteLater()
        try:
            data = json.loads(out) if out.strip() else None
        except json.JSONDecodeError:
            data = None
        if status == QProcess.ExitStatus.CrashExit:
            code = code or -1
        self._results.append(EngineResult(code, data, explain(err.strip())))
        if code or len(self._results) == len(self._commands):
            self.done.emit(self._results)
        else:
            self.start()

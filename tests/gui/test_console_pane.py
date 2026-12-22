# implements: TOOL-UIX-240
"""The Console tab, driven without a display (offscreen Qt): engine calls, runs, cancels and failures."""

from __future__ import annotations

import os
import sys
import time
from collections.abc import Callable, Iterator

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QCoreApplication, QEvent, QProcess
from PySide6.QtWidgets import QApplication

import ectt.gui.window as window_module
from ectt.gui.commandlog import (
    LOG,
    CommandLog,
    cancelled_outcome,
    change_directory_line,
    exit_outcome,
    runnable_line,
)
from ectt.gui.consolepane import ConsolePane
from ectt.gui.engine import call
from ectt.gui.window import MainWindow


@pytest.fixture(scope="module")
def app() -> QApplication:
    return QApplication.instance() or QApplication(sys.argv[:1])  # type: ignore[return-value]


@pytest.fixture(autouse=True)
def fresh_log() -> Iterator[None]:
    LOG.clear()
    yield
    LOG.clear()


def _lines(pane: ConsolePane) -> list[str]:
    return pane.output.toPlainText().splitlines()


def _select(window: MainWindow, name: str) -> None:
    names = [window.operations.item(index).text() for index in range(window.operations.count())]
    window.operations.setCurrentRow(names.index(name))


def _wait_until(app: QApplication, done: Callable[[], bool], seconds: float = 30) -> None:
    deadline = time.monotonic() + seconds
    while not done():
        if time.monotonic() > deadline:
            raise AssertionError("timed out waiting for the run to finish")
        app.processEvents()
        time.sleep(0.01)


def test_the_pane_shows_an_engine_call_as_a_line_to_paste_and_its_exit(app: QApplication) -> None:
    """verifies: TOOL-UIX-240 - every command the window runs is listed, in order."""
    pane = ConsolePane()
    call(["version"])
    number = LOG.entries()[-1].number
    assert _lines(pane) == [change_directory_line(os.getcwd()), runnable_line(["version"]), f"# [{number}] exit code 0"]


def test_commands_run_before_the_tab_was_built_are_listed_too(app: QApplication) -> None:
    """verifies: TOOL-UIX-240"""
    call(["version"])
    assert _lines(ConsolePane())[1] == runnable_line(["version"])


def test_a_cancelled_command_reads_cancelled(app: QApplication) -> None:
    """verifies: TOOL-UIX-240 - the outcome is the cancel, whatever the exit that follows."""
    pane = ConsolePane()
    entry = LOG.begin(["build-run"], "/work")
    LOG.finish(entry, cancelled_outcome())
    LOG.finish(entry, exit_outcome(-9))
    assert _lines(pane)[-1] == f"# [{entry.number}] cancelled"


def test_a_deleted_pane_does_not_break_later_commands(app: QApplication) -> None:
    """verifies: TOOL-UIX-240 - each window subscribes to the one log; a closed window stops listening."""
    log = CommandLog()
    pane = ConsolePane(log)
    pane.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    log.begin(["version"], "/work")  # must not raise


def test_a_run_that_finishes_reads_its_exit_code(app: QApplication) -> None:
    """verifies: TOOL-UIX-240 - a normal exit from the Operations tab reaches the Console."""
    window = MainWindow()
    _select(window, "version")
    window.run_button.click()
    _wait_until(app, lambda: window._process is None)
    assert _lines(window.console_pane)[-1] == f"# [{LOG.entries()[-1].number}] exit code 0"


def test_a_crashed_run_is_listed_as_crashed_not_as_an_exit_code(app: QApplication) -> None:
    """verifies: TOOL-UIX-240 - the window passes the exit status on, so a crash reads as a crash."""
    window = MainWindow()
    window._entry = LOG.begin(["version"], "/work")
    window._process = QProcess(window)  # never started: only its exit status matters here
    window._finished(-11, QProcess.ExitStatus.CrashExit)
    assert window._entry.outcome == exit_outcome(-11, crashed=True)
    assert _lines(window.console_pane)[-1].endswith("crashed")


def test_a_run_that_cannot_start_is_recorded_as_failed_and_the_window_is_usable_again(
    app: QApplication, monkeypatch: pytest.MonkeyPatch
) -> None:
    """verifies: TOOL-UIX-240 - a command that never starts is listed, and the window clears its state."""
    monkeypatch.setattr(window_module, "process_command", lambda argv: ("/no/such/program", []))
    window = MainWindow()
    _select(window, "version")
    window.run_button.click()
    # Qt reports a failed start synchronously on Windows but from the event loop on Linux.
    _wait_until(app, lambda: window._process is None)
    assert _lines(window.console_pane)[-1].endswith("failed to start")
    assert window._process is None and window.run_button.isEnabled()


def test_stopping_a_running_operation_reads_cancelled(app: QApplication, monkeypatch: pytest.MonkeyPatch) -> None:
    """verifies: TOOL-UIX-240 - a stopped run is listed as cancelled, not as its kill code."""
    monkeypatch.setattr(window_module, "process_command", lambda argv: (sys.executable, ["-c", "import time; time.sleep(60)"]))
    window = MainWindow()
    _select(window, "version")
    window.run_button.click()
    window._stop_operation()
    assert _lines(window.console_pane)[-1].endswith("cancelled")

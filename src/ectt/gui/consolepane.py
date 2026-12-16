# implements: TOOL-UIX-240
"""The Console tab: every engine command the window runs, as lines to paste into a terminal.

Needs PySide6 (the optional ``gui`` extra). The rules for what a line says are in commandlog, which
has no Qt, so they are tested without a display.
"""

from __future__ import annotations

from PySide6.QtWidgets import QPlainTextEdit, QVBoxLayout, QWidget

from ectt.core.text import message as text_for
from ectt.gui.commandlog import LOG, CommandLog, LogEntry, console_lines

__all__ = ["ConsolePane"]

# A session of ordinary use stays well under this; the bound stops one long run from growing the widget without limit.
MAX_LINES = 20000


class ConsolePane(QWidget):
    """Read-only, in the order the commands began. Shows the history already logged, then follows the log."""

    def __init__(self, log: CommandLog = LOG) -> None:
        super().__init__()
        self._last_dir: str | None = None
        self.output = QPlainTextEdit()
        self.output.setReadOnly(True)
        self.output.setMaximumBlockCount(MAX_LINES)
        self.output.setAccessibleName(text_for("gui.tab.console"))
        self.output.setPlaceholderText(text_for("gui.console.none"))
        layout = QVBoxLayout(self)
        layout.addWidget(self.output)
        for entry in log.entries():
            self._show(entry, finished=False)
            if entry.finished:
                self._show(entry, finished=True)
        log.subscribe(self._on_event)
        # The log outlives this widget (each window subscribes to it); stop listening once the widget is gone.
        self.destroyed.connect(lambda *_: log.unsubscribe(self._on_event))

    def _on_event(self, entry: LogEntry, finished: bool) -> None:
        self._show(entry, finished=finished)

    def _show(self, entry: LogEntry, *, finished: bool) -> None:
        for line in console_lines(entry, finished=finished, last_dir=self._last_dir):
            self.output.appendPlainText(line)
        if not finished:
            self._last_dir = entry.cwd

# implements: TOOL-UIX-240
"""Every engine command the window runs, in order, for the Console tab (TOOL-UIX-240).

No Qt here, so the rules are tested without a display. Each call into the engine and each external
process the window starts is recorded here, once when it begins and once when it ends. The Console
tab renders these entries as lines a terminal can run, and tests/gui/test_console_log.py fails when
a new starter bypasses the log.
"""

from __future__ import annotations

import os
import re
import shlex
import sys
from collections import deque
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from ectt.core.text import message as text_for

__all__ = ["LOG", "CommandLog", "LogEntry", "console_lines", "exit_outcome", "runnable_line"]

LIMIT = 5000  # commands kept for the Console tab; the oldest drop out first

Listener = Callable[["LogEntry", bool], None]

# Words that need no quotes in either cmd.exe or PowerShell (a comma or ``+`` would be an operator in PowerShell).
_PLAIN_WORD = re.compile(r"[A-Za-z0-9_./:\\=-]+")


@dataclass
class LogEntry:
    number: int  # 1, 2, ... for the session; numbers the command and its outcome in the Console tab
    argv: tuple[str, ...]  # the arguments after ``ectt.cli``, or after ``program``, exactly as executed
    cwd: str  # relative paths in argv resolve against this
    outcome: str = ""  # empty while the command runs
    program: str = ""  # another program the window started, such as a debugger; "" for an engine command

    @property
    def finished(self) -> bool:
        return bool(self.outcome)


class CommandLog:
    """Commands in the order they began. A listener hears each begin and each finish."""

    def __init__(self, limit: int = LIMIT) -> None:
        self._entries: deque[LogEntry] = deque(maxlen=limit)
        self._listeners: list[Listener] = []
        self._count = 0

    def begin(self, argv: Sequence[str], cwd: str | None = None, program: str = "") -> LogEntry:
        self._count += 1
        entry = LogEntry(self._count, tuple(argv), os.getcwd() if cwd is None else cwd, program=program)
        self._entries.append(entry)
        self._emit(entry, finished=False)
        return entry

    def finish(self, entry: LogEntry, outcome: str) -> None:
        """Record how a command ended. The first outcome stands: a cancel is not overwritten by the exit that follows."""
        if entry.finished:
            return
        entry.outcome = outcome
        self._emit(entry, finished=True)

    def entries(self) -> tuple[LogEntry, ...]:
        return tuple(self._entries)

    def subscribe(self, listener: Listener) -> None:
        self._listeners.append(listener)

    def unsubscribe(self, listener: Listener) -> None:
        if listener in self._listeners:
            self._listeners.remove(listener)

    def clear(self) -> None:
        self._entries.clear()

    def _emit(self, entry: LogEntry, *, finished: bool) -> None:
        for listener in tuple(self._listeners):
            listener(entry, finished)


LOG = CommandLog()


def exit_outcome(code: int, crashed: bool = False) -> str:
    return text_for("gui.console.crashed") if crashed else text_for("gui.console.exit", code=code)


def cancelled_outcome() -> str:
    return text_for("gui.console.cancelled")


def failed_outcome() -> str:
    return text_for("gui.console.failed_to_start")


def raised_outcome() -> str:
    return text_for("gui.console.raised")


def console_lines(entry: LogEntry, *, finished: bool, last_dir: str | None) -> list[str]:
    """The lines one event adds to the Console tab.

    Every line is something a terminal runs, except the outcome, which is a ``#`` comment that
    bash and PowerShell ignore. A command that starts in a different directory from the one before
    is preceded by a command that changes to that directory, because a relative path in it
    resolves against where it ran.
    """
    if finished:
        return [text_for("gui.console.outcome", number=entry.number, outcome=entry.outcome)]
    lines = [change_directory_line(entry.cwd)] if entry.cwd != last_dir else []
    return [*lines, runnable_line(entry.argv, program=entry.program)]


def change_directory_line(path: str, windows: bool | None = None) -> str:
    """The command that moves a terminal to ``path``: ``pushd`` on Windows (cmd.exe and PowerShell), ``cd`` elsewhere."""
    if windows is None:
        windows = sys.platform == "win32"
    return f"pushd {_windows_word(path)}" if windows else f"cd {shlex.quote(path)}"


def runnable_line(argv: Sequence[str], windows: bool | None = None, program: str = "") -> str:
    """The line to paste into a terminal to run ``argv`` with the interpreter that runs the window.

    The project installs no ``ectt`` command, so the line names the interpreter and the module, as
    the window itself runs them. POSIX shells get shell quoting. On Windows a word is quoted only
    when it holds a character that cmd.exe or PowerShell would read as syntax, so ``&``, ``|``,
    ``<``, ``>`` and ``^`` stay literal inside the quotes, and the interpreter path stays bare.
    With ``program`` the line runs that instead of the engine; on Windows a path that would need
    quotes is named bare, to be found on PATH.
    """
    if windows is None:
        windows = sys.platform == "win32"
    if program and windows and not _PLAIN_WORD.fullmatch(program):
        program = program.replace("\\", "/").rsplit("/", 1)[-1]
    words = [program, *argv] if program else [sys.executable, "-m", "ectt.cli", *argv]
    if not windows:
        return shlex.join(words)
    return " ".join(_windows_word(word) for word in words)


def _windows_word(word: str) -> str:
    if _PLAIN_WORD.fullmatch(word):
        return word
    escaped = re.sub(r'(\\*)"', r'\1\1\\"', word)  # a backslash run before a quote is doubled, the quote escaped
    escaped = re.sub(r"(\\+)$", r"\1\1", escaped)  # and before the closing quote as well
    return f'"{escaped}"'

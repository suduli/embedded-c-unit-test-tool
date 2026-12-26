# implements: TOOL-UIX-230, TOOL-UIX-240
"""Open a console with a debugger in it. What to run is the answer of ``debug-prepare`` (TOOL-UIX-010)."""

from __future__ import annotations

import shlex
import shutil
import sys

from ectt.core.text import message as text_for
from ectt.gui.commandline import start_in_console
from ectt.gui.commandlog import LOG, failed_outcome

__all__ = ["open_console"]

# How each terminal takes the command to run: as separate arguments after this one.
_TERMINALS = (("x-terminal-emulator", "-e"), ("gnome-terminal", "--"), ("konsole", "-e"), ("xterm", "-e"))


def open_console(argv: list[str], cwd: str) -> str:
    """Start ``argv`` in a console of its own: "" when it started, else what to tell the user."""
    command = argv
    if sys.platform != "win32":
        terminal = next(([path, flag] for name, flag in _TERMINALS if (path := shutil.which(name))), None)
        if terminal is None:
            return text_for("gui.debug.no_terminal", command=shlex.join(argv))
        command = [*terminal, *argv]
    entry = LOG.begin(argv[1:], cwd, program=argv[0])
    try:
        start_in_console(command, cwd)
    except OSError as exc:
        LOG.finish(entry, failed_outcome())
        return text_for("gui.debug.console_failed", why=exc)
    LOG.finish(entry, text_for("gui.console.detached"))
    return ""

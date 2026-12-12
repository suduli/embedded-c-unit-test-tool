"""Turn an operation and the values typed into its form into a CLI command.

No Qt here, so the same rules are tested without a display and the GUI can
never offer something the command line cannot do (TOOL-UIX-010).
"""

from __future__ import annotations

import contextlib
import os
import shlex
import signal
import subprocess
import sys
from collections.abc import Mapping

from ectt.api.catalogue import Argument, Operation

__all__ = ["build_argv", "missing_required", "show_command"]


def missing_required(operation: Operation, values: Mapping[str, str | bool]) -> list[str]:
    """Names of required arguments that have no value yet, in catalogue order."""
    return [
        argument.name
        for argument in operation.arguments
        if argument.required and not _given(argument, values.get(argument.name))
    ]


def build_argv(operation: Operation, values: Mapping[str, str | bool]) -> list[str]:
    """The argument list after ``ectt`` for ``operation`` with ``values``.

    Arguments with no value (empty text, an unticked flag) are left out so the
    engine applies its own default. Order follows the catalogue, so the same
    form always gives the same command.
    """
    argv = [operation.name]
    for argument in operation.arguments:
        value = values.get(argument.name)
        if not _given(argument, value):
            continue
        if argument.kind == "flag":
            argv.append(argument.name)
        else:
            argv.extend([argument.name, str(value).strip()])
    return argv


def show_command(argv: list[str]) -> str:
    """The command as a person would type it, with quoting for the shell."""
    return " ".join(["ectt", *(shlex.quote(part) for part in argv)])


#: Makes the child a process-group leader, then becomes the real command (POSIX only).
_OWN_GROUP = "import os, sys; os.setsid(); os.execv(sys.executable, [sys.executable, *sys.argv[1:]])"


def process_command(argv: list[str]) -> tuple[str, list[str]]:
    """Program and arguments that run ``argv`` with the interpreter running the GUI.

    The process can be stopped together with what it starts, with ``kill_process_tree``.
    """
    command = ["-m", "ectt.cli", *argv]
    if os.name != "nt":
        command = ["-c", _OWN_GROUP, *command]
    return sys.executable, command


def kill_process_tree(pid: int) -> None:
    """Stop a process started with ``process_command`` and all its descendants.

    Call it while that process is still alive; a build leaves a compiler or a test running otherwise.
    """
    if pid <= 0:
        return
    if sys.platform == "win32":
        taskkill = os.path.join(os.environ.get("SYSTEMROOT", r"C:\Windows"), "System32", "taskkill.exe")
        subprocess.run(
            [taskkill, "/T", "/F", "/PID", str(pid)],
            capture_output=True, check=False, creationflags=subprocess.CREATE_NO_WINDOW,
        )
    else:
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.killpg(pid, signal.SIGKILL)


def _given(argument: Argument, value: str | bool | None) -> bool:
    if argument.kind == "flag":
        return value is True
    return isinstance(value, str) and value.strip() != ""

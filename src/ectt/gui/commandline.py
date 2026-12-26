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
from pathlib import Path

from ectt.api.catalogue import Argument, Operation

__all__ = ["ask_system", "build_argv", "missing_required", "show_command"]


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


def start_in_console(argv: list[str], cwd: str) -> None:
    """Start ``argv`` without waiting for it, in a console of its own on Windows. The caller logs it."""
    flags = 0
    if sys.platform == "win32":
        flags = subprocess.CREATE_NEW_CONSOLE
    subprocess.Popen(argv, cwd=cwd, creationflags=flags)


def process_command(argv: list[str]) -> tuple[str, list[str]]:
    """Program and arguments that run ``argv`` with the interpreter running the GUI."""
    return sys.executable, ["-m", "ectt.cli", *argv]


def ask_system(argv: list[str]) -> str:
    """What a short system query prints, or "" when it cannot be asked. Not an engine command, so it is not logged."""
    try:
        return subprocess.run(argv, capture_output=True, text=True, timeout=1, check=False).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def _parents() -> dict[int, int]:
    """Parent of every process (POSIX): from /proc, or from ``ps`` where there is none."""
    found: dict[int, int] = {}
    for stat in Path("/proc").glob("[0-9]*/stat"):
        with contextlib.suppress(OSError):
            found[int(stat.parent.name)] = int(stat.read_text(errors="replace").rpartition(")")[2].split()[1])
    if not found:
        listed = subprocess.run(["ps", "-A", "-o", "pid=,ppid="], capture_output=True, text=True, check=False)
        found = {int(pid): int(parent) for pid, parent in (line.split() for line in listed.stdout.splitlines())}
    return found


def kill_process_tree(pid: int) -> None:
    """Stop a process and all its descendants.

    Call it while that process is still alive; a build leaves a compiler or a test running otherwise.
    The child stays in the caller's process group, so a terminal's Ctrl+C or hangup still reaches it.
    """
    if pid <= 0:
        return
    if sys.platform == "win32":
        taskkill = os.path.join(os.environ.get("SYSTEMROOT", r"C:\Windows"), "System32", "taskkill.exe")
        subprocess.run(
            [taskkill, "/T", "/F", "/PID", str(pid)],
            capture_output=True, check=False, creationflags=subprocess.CREATE_NO_WINDOW,
        )
        return
    stopped: set[int] = set()
    found = {pid}
    while found:  # freeze each generation before looking again, so none can be started unseen
        for process in found:
            with contextlib.suppress(ProcessLookupError, PermissionError):
                os.kill(process, signal.SIGSTOP)
        stopped |= found
        found = {child for child, parent in _parents().items() if parent in stopped} - stopped
    for process in stopped:
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.kill(process, signal.SIGKILL)


def _given(argument: Argument, value: str | bool | None) -> bool:
    if argument.kind == "flag":
        return value is True
    return isinstance(value, str) and value.strip() != ""

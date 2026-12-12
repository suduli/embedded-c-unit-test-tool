"""Turn an operation and the values typed into its form into a CLI command.

No Qt here, so the same rules are tested without a display and the GUI can
never offer something the command line cannot do (TOOL-UIX-010).
"""

from __future__ import annotations

import shlex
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


def process_command(argv: list[str]) -> tuple[str, list[str]]:
    """Program and arguments that run ``argv`` with the interpreter running the GUI."""
    return sys.executable, ["-m", "ectt.cli", *argv]


def _given(argument: Argument, value: str | bool | None) -> bool:
    if argument.kind == "flag":
        return value is True
    return isinstance(value, str) and value.strip() != ""

# implements: TOOL-UIX-010
"""The GUI builds only commands the CLI can run (TOOL-UIX-010)."""

from __future__ import annotations

import pytest

from ectt.api.catalogue import Argument, Operation, default_catalogue
from ectt.cli.generator import build_parser
from ectt.gui.commandline import (
    build_argv,
    missing_required,
    process_command,
    show_command,
)

OPERATION = Operation(
    name="demo",
    summary="demo",
    cli_equivalent="ectt demo",
    arguments=(
        Argument("--source", required=True),
        Argument("--count", kind="int"),
        Argument("--verbose", kind="flag"),
    ),
)


def test_empty_values_are_left_out_and_order_follows_the_catalogue() -> None:
    """verifies: TOOL-UIX-010 - the engine applies its own defaults."""
    argv = build_argv(OPERATION, {"--verbose": True, "--source": " a.c ", "--count": ""})
    assert argv == ["demo", "--source", "a.c", "--verbose"]


def test_required_arguments_are_reported_until_given() -> None:
    """verifies: TOOL-UIX-010"""
    assert missing_required(OPERATION, {}) == ["--source"]
    assert missing_required(OPERATION, {"--source": "   "}) == ["--source"]
    assert missing_required(OPERATION, {"--source": "a.c"}) == []


def test_the_shown_command_is_quoted_for_a_shell() -> None:
    """verifies: TOOL-UIX-010"""
    assert show_command(["demo", "--source", "my file.c"]) == "ectt demo --source 'my file.c'"


def test_the_process_runs_the_cli_module() -> None:
    """verifies: TOOL-UIX-010"""
    program, args = process_command(["demo"])
    assert args == ["-m", "ectt.cli", "demo"] and program


@pytest.mark.parametrize("name", default_catalogue().names())
def test_every_catalogue_operation_builds_a_command_the_parser_accepts(name: str) -> None:
    """verifies: TOOL-UIX-010 - no capability exists in the GUI but not on the command line."""
    operation = default_catalogue().get(name)
    values: dict[str, str | bool] = {}
    for argument in operation.arguments:
        if argument.required:
            values[argument.name] = "1" if argument.kind in ("int", "float") else "x"
    argv = build_argv(operation, values)
    namespace = build_parser(default_catalogue()).parse_args(argv)
    assert namespace.operation == name

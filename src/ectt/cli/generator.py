"""Catalogue-driven parser generation for the ectt CLI (WP-CLI-01).

The parser is generated from the engine operation catalogue (DSN-CLI-010):
one subcommand per catalogue operation, derived from the catalogue's own
metadata. A capability added to the catalogue is automatically reachable
from the CLI; a capability absent from the catalogue is unreachable from
any front-end (TOOL-UIX-010).

Satisfies: TOOL-CIC-010.
Design: SDD-002 §9.3.
"""

from __future__ import annotations

import argparse

from ectt.api.catalogue import Catalogue, Operation
from ectt.cli.diagnostics import add_diagnostic_options
from ectt.core.text import message as text_for

__all__ = [
    "add_operation_arguments",
    "build_parser",
    "command_names",
]


def command_names(catalogue: Catalogue) -> list[str]:
    """Return the CLI subcommand names, which are exactly the catalogue's."""
    return catalogue.names()


def add_operation_arguments(parser: argparse.ArgumentParser, operation: Operation) -> None:
    """Add one operation's catalogue arguments to its subparser.

    The arguments come from the catalogue, so the generated parser and the
    operation's own parser read the same spec: a command cannot accept one
    set of arguments in one place and another set in the other.
    """
    for argument in operation.arguments:
        if argument.kind == "flag":
            parser.add_argument(argument.name, action="store_true", help=argument.help)
            continue
        parser.add_argument(
            argument.name,
            required=argument.required,
            type={"str": str, "int": int, "float": float}[argument.kind],
            default=argument.default,
            help=argument.help,
        )


def build_parser(catalogue: Catalogue) -> argparse.ArgumentParser:
    """Build the non-interactive CLI parser from ``catalogue``.

    One subparser per catalogue operation, with the operation's own
    arguments from the catalogue. ``--list-commands`` prints the catalogue
    names deterministically for automated verification.
    """
    parser = argparse.ArgumentParser(
        prog="ectt",
        description=text_for("cli.generator.non_interactive_cli_of_the"),
    )
    parser.add_argument(
        "--list-commands",
        action="store_true",
        help=text_for("cli.generator.print_the_catalogue_operation_names"),
    )
    add_diagnostic_options(parser)
    subparsers = parser.add_subparsers(dest="operation", metavar="OPERATION")
    for name in catalogue.names():
        operation = catalogue.get(name)
        sub = subparsers.add_parser(name, help=operation.summary)
        sub.add_argument("--target-id", help=text_for("cli.generator.session_id_of_the_targeted"))
        add_operation_arguments(sub, operation)
    return parser

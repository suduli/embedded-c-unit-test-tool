"""Dispatch layer for the ectt CLI (WP-CLI-01).

Maps a parsed catalogue command onto the executor registered for it. The
registry is filled by the packages that implement each engine operation;
a catalogue operation without an executor in this build fails safe — the
error is reported and the process exits non-zero, never faking success
(TOOL-NFR-090).

Satisfies: TOOL-CIC-010, TOOL-CIC-020.
"""

from __future__ import annotations

import argparse
import functools
import sys
from collections.abc import Callable
from typing import TextIO

from ectt.api.catalogue import Catalogue, default_catalogue
from ectt.cli.diagnostics import CommandLog, finish
from ectt.cli.errors import (
    CliError,
    OperationNotAvailable,
    print_error,
)
from ectt.cli.exit_codes import EXIT_TOOL_ERROR, EXIT_USAGE, exit_code_for_category
from ectt.cli.generator import build_parser, command_names
from ectt.core.errors import EcttError
from ectt.core.text import message as text_for

__all__ = [
    "Dispatcher",
    "OperationNotAvailable",
    "default_dispatcher",
    "run",
]

#: Handler signature: receives the parsed argparse namespace.
Handler = Callable[[argparse.Namespace], int]

#: Exit code for an operation the build cannot execute yet: a tool error
#: (TOOL-CIC-030 table in ``ectt.cli.exit_codes``).
EXIT_OPERATION_NOT_AVAILABLE = EXIT_TOOL_ERROR


class Dispatcher:
    """Registry of executors for catalogue operations."""

    def __init__(self) -> None:
        self._handlers: dict[str, Handler] = {}

    def register(self, operation: str, handler: Handler) -> None:
        """Wire ``handler`` as the executor of catalogue operation ``operation``."""
        if operation in self._handlers:
            raise CliError(
                text_for("cli.dispatch.handler_already_registered_for_operation", operation=operation),
                reason="duplicate_handler",
            )
        self._handlers[operation] = handler

    def has(self, operation: str) -> bool:
        """Return whether ``operation`` has an executor wired."""
        return operation in self._handlers

    def dispatch(self, namespace: argparse.Namespace) -> int:
        """Execute the parsed command, refusing unwired operations fail-safe."""
        operation = getattr(namespace, "operation", None)
        if operation is None:
            raise CliError(text_for("cli.dispatch.no_operation_given"), reason="no_operation")
        handler = self._handlers.get(operation)
        if handler is None:
            raise OperationNotAvailable(
                text_for("cli.dispatch.operation_is_published_in_the", operation=operation),
                operation=operation,
            )
        return handler(namespace)


def _bound(
    handler: Callable[[argparse.Namespace, TextIO], int], stdout: TextIO, namespace: argparse.Namespace
) -> int:
    return handler(namespace, stdout)


def default_dispatcher(stdout: TextIO) -> Dispatcher:
    """The dispatcher with every executor this build ships, writing to ``stdout``.

    The command modules are imported here so that building the parser stays
    free of engine imports.
    """
    from ectt.cli import (
        analyze_command,
        archive_commands,
        build_run,
        commands,
        compiler_check_command,
        coverage_annotate,
        coverage_run,
        debug_prepare,
        environment_check_command,
        function_list,
        generate_harness,
        justification_commands,
        project_commands,
        report_generate,
        scope_commands,
        test_case_commands,
        trace_matrix,
        tree_command,
        version_command,
    )

    handlers: dict[str, Callable[[argparse.Namespace, TextIO], int]] = {
        **commands.HANDLERS,
        **analyze_command.HANDLERS,
        **version_command.HANDLERS,
        **compiler_check_command.HANDLERS,
        **environment_check_command.HANDLERS,
        **archive_commands.HANDLERS,
        **project_commands.HANDLERS,
        **function_list.HANDLERS,
        **scope_commands.HANDLERS,
        **test_case_commands.HANDLERS,
        **tree_command.HANDLERS,
        **trace_matrix.HANDLERS,
        **coverage_annotate.HANDLERS,
        **report_generate.HANDLERS,
        **justification_commands.HANDLERS,
        coverage_run.COVERAGE_RUN_COMMAND: coverage_run.run_coverage_run_command,
        build_run.BUILD_RUN_COMMAND: build_run.run_build_run_command,
        debug_prepare.DEBUG_PREPARE_COMMAND: debug_prepare.run_debug_prepare_command,
        generate_harness.GENERATE_HARNESS_COMMAND: generate_harness.execute_generate_harness,
    }
    dispatcher = Dispatcher()
    for name, handler in handlers.items():
        dispatcher.register(name, functools.partial(_bound, handler, stdout))
    return dispatcher


def run(
    argv: list[str] | None = None,
    *,
    catalogue: Catalogue | None = None,
    dispatcher: Dispatcher | None = None,
    stdout: TextIO | None = None,
    stderr: TextIO | None = None,
) -> int:
    """Run one non-interactive CLI invocation and return the exit code.

    ``stdout``/``stderr`` default to the process streams so the CLI operates
    on plain stdio with no display server (TOOL-CIC-020).
    """
    catalogue = catalogue if catalogue is not None else default_catalogue()
    stdout = stdout if stdout is not None else sys.stdout
    stderr = stderr if stderr is not None else sys.stderr

    parser = build_parser(catalogue)
    namespace = parser.parse_args(argv)

    if namespace.list_commands:
        for name in command_names(catalogue):
            print(name, file=stdout)
        return 0

    if getattr(namespace, "operation", None) is None:
        parser.print_help(stderr)
        return EXIT_USAGE

    log = CommandLog(namespace, stderr)
    log.started()
    try:
        dispatcher = dispatcher if dispatcher is not None else default_dispatcher(stdout)
        code = dispatcher.dispatch(namespace)
    except EcttError as exc:
        # Every ectt exception category maps onto the stable documented
        # table (TOOL-CIC-030); the error is reported and the process exits
        # non-zero, never faking success (TOOL-NFR-090, WP-CORE-02).
        print_error(exc, stderr)
        log.failed(str(exc))
        code = exit_code_for_category(exc.category)
    except (ValueError, KeyError, TypeError, OSError) as exc:
        # Unreadable or malformed input, as the command runners report it.
        print_error(exc, stderr)
        log.failed(str(exc))
        code = exit_code_for_category("api")
    return finish(log, code, namespace.diagnostic_bundle, stderr)

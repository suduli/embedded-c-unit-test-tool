# implements: TOOL-NFR-130, TOOL-NFR-160
"""Command-level logging and the diagnostic bundle (WP-CORE-06).

The command layer logs what it does: a command's start, its options, its end
and its failure, at the verbosity given with ``--verbosity``. The log is
recorded for the bundle and echoed to standard error only at ``verbose`` and
``debug``, so a default run prints nothing more than before. ``--diagnostic-bundle
PATH`` writes the bundle (version, configuration, log, command, exit status and
the documented manifest) after the command ends, whether or not it failed.

Option values appear in the bundle, cut at 200 characters (inline JSON only as a size); option names are
logged at ``verbose`` and values only at ``debug``. Nothing here reads a
source file, so nothing quotes source (TOOL-SEC-120).

Satisfies: TOOL-NFR-130, TOOL-NFR-160.
"""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import TextIO

from ectt.cli.exit_codes import EXIT_SUCCESS, EXIT_TOOL_ERROR
from ectt.core.determinism import canonical_json
from ectt.core.logging import EcttLogger, Verbosity, build_diagnostic_bundle
from ectt.core.provenance import tool_version
from ectt.core.text import message as text_for

__all__ = [
    "VERBOSITY_CHOICES",
    "CommandLog",
    "add_diagnostic_options",
    "write_bundle",
]

VERBOSITY_CHOICES = tuple(level.name.lower() for level in Verbosity)

_VALUE_LIMIT = 200
_NOT_OPTIONS = frozenset({"operation", "list_commands", "verbosity", "diagnostic_bundle"})


def add_diagnostic_options(parser: argparse.ArgumentParser) -> None:
    """Add the two options every command accepts, written before the command name."""
    parser.add_argument(
        "--verbosity",
        choices=VERBOSITY_CHOICES,
        default="normal",
        help=text_for("cli.arg.verbosity.help"),
    )
    parser.add_argument(
        "--diagnostic-bundle",
        metavar="PATH",
        default=None,
        help=text_for("cli.arg.diagnostic_bundle.help"),
    )


def _shown(value: object) -> str:
    """An option value as the bundle records it.

    Inline JSON (``--stubs``, ``--headers``, ``--coverage`` ...) can carry text taken from the
    user's source, so only its size is recorded (TOOL-SEC-120).
    """
    text = str(value)
    if text.lstrip()[:1] in ("{", "["):
        return text_for("cli.log.inline_json", size=len(text))
    return text[:_VALUE_LIMIT]


def _options(namespace: argparse.Namespace) -> dict[str, str]:
    """The options the user gave, by their command-line spelling."""
    given = {
        "--" + key.replace("_", "-"): _shown(value)
        for key, value in vars(namespace).items()
        if key not in _NOT_OPTIONS and value is not None
    }
    return dict(sorted(given.items()))


class CommandLog:
    """One command's log: recorded for the bundle, echoed at verbose and above."""

    def __init__(self, namespace: argparse.Namespace, stderr: TextIO) -> None:
        self.operation = str(getattr(namespace, "operation", ""))
        self.verbosity = Verbosity[str(getattr(namespace, "verbosity", "normal")).upper()]
        self.options = _options(namespace)
        self.logger = EcttLogger(self.verbosity)
        self._stderr = stderr

    def _log(self, level: Verbosity, line: str) -> None:
        self.logger.log(line, level=level)
        if level <= self.verbosity >= Verbosity.VERBOSE:
            print(text_for("cli.log.line", line=line), file=self._stderr)

    def started(self) -> None:
        self._log(Verbosity.NORMAL, text_for("cli.log.started", operation=self.operation))
        self._log(Verbosity.VERBOSE, text_for("cli.log.options", names=" ".join(self.options) or "-"))
        for name, value in self.options.items():
            self._log(Verbosity.DEBUG, text_for("cli.log.option_value", name=name, value=value))

    def failed(self, detail: str) -> None:
        self._log(Verbosity.NORMAL, text_for("cli.log.failed", detail=detail))

    def finished(self, code: int) -> None:
        self._log(Verbosity.NORMAL, text_for("cli.log.finished", code=code))


def write_bundle(path: str, log: CommandLog, exit_status: int) -> None:
    """Write the diagnostic bundle for the command that just ended."""
    bundle = build_diagnostic_bundle(
        configuration=log.options,
        logger=log.logger,
        command=f"ectt {log.operation}",
        exit_status=exit_status,
        ectt_version=tool_version(),
    )
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(canonical_json(bundle.to_dict()), encoding="utf-8", newline="")


def finish(
    log: CommandLog, code: int, bundle_path: str | None, stderr: TextIO
) -> int:
    """Log the end, write the bundle when asked, and return the exit code.

    A bundle that cannot be written is reported and makes a successful command
    exit non-zero: a requested file that is not there is not a success.
    """
    log.finished(code)
    if bundle_path is None:
        return code
    try:
        write_bundle(bundle_path, log, code)
    except OSError as exc:
        print(text_for("cli.bundle.write_failed", path=bundle_path, exc=exc), file=stderr)
        return code if code != EXIT_SUCCESS else EXIT_TOOL_ERROR
    return code

"""Error classes for the ectt CLI (WP-CLI-01).

Satisfies: TOOL-CIC-010, TOOL-NFR-090.
"""

from __future__ import annotations

import json
import os
from typing import ClassVar, TextIO

from ectt.core.errors import EcttError
from ectt.core.text import message as text_for

__all__ = [
    "ERROR_FIELDS_ENV",
    "ERROR_FIELDS_PREFIX",
    "CliError",
    "OperationNotAvailable",
    "print_error",
]

#: Set by the window: an error is then also printed as one line of JSON, for it to explain.
ERROR_FIELDS_ENV = "ECTT_ERROR_FIELDS"
ERROR_FIELDS_PREFIX = "ectt: error-fields: "


def print_error(exc: Exception, stream: TextIO) -> None:
    """The error line every command prints, and its fields when they were asked for."""
    print(text_for("cli.error_line", exc=exc), file=stream)
    if isinstance(exc, EcttError) and os.environ.get(ERROR_FIELDS_ENV):
        print(ERROR_FIELDS_PREFIX + json.dumps(exc.to_dict()), file=stream)


class CliError(EcttError):
    """Base exception for CLI failures."""

    category: ClassVar[str] = "cli"

    def __init__(
        self,
        message: str,
        *,
        reason: str = "cli_error",
    ) -> None:
        super().__init__(message, reason=reason)


class OperationNotAvailable(CliError):
    """Raised when a catalogue operation has no executor wired in this build.

    The catalogue publishes the capability surface; executors arrive with the
    packages that implement each operation. Failing safe here never fakes a
    success (TOOL-NFR-090).
    """

    def __init__(
        self,
        message: str,
        *,
        operation: str,
        reason: str = "operation_not_available",
    ) -> None:
        super().__init__(message, reason=reason)
        self.operation = operation

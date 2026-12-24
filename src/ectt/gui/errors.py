# implements: TOOL-UIX-360
"""Say what an engine error means: what happened, why, and one next step. No Qt here.

The engine prints ``ectt: error: ...`` for a person at a terminal. Asked with
``ERROR_FIELDS_ENV``, it also prints the error's structured fields, and the
window builds its message from those.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from typing import TYPE_CHECKING, Any

from ectt.cli.errors import ERROR_FIELDS_ENV, ERROR_FIELDS_PREFIX
from ectt.core.text import UnknownMessageKeyError
from ectt.core.text import message as text_for

if TYPE_CHECKING:
    from PySide6.QtCore import QProcess

__all__ = ["ErrorReader", "ask_for_error_fields", "ended", "explain", "explain_fields"]

_ERROR_PREFIX = text_for("cli.error_line", exc="")
_TRACEBACK = "Traceback (most recent call last):"


def explain_fields(fields: Mapping[str, Any]) -> str:
    """Three lines from the fields of an ``EcttError``."""
    category, reason = str(fields.get("category") or "internal"), str(fields.get("reason") or "")
    try:
        what, step = text_for(f"gui.error.what.{category}"), text_for(f"gui.error.next.{category}")
    except UnknownMessageKeyError:  # a category added since: still say something
        what, step = text_for("gui.error.what.internal"), text_for("gui.error.next.internal")
    message, path = str(fields.get("message") or ""), str(fields.get("path") or "")
    why = text_for("gui.error.why", message=message)
    if reason:
        why = text_for("gui.error.reason", why=why, reason=reason)
    if path and path not in message:
        why = text_for("gui.error.file", why=why, path=path)
    return "\n".join((what, why, step))


class ErrorReader:
    """Reads a command's lines, keeping back the ones an explanation replaces."""

    def __init__(self) -> None:
        self._fields: dict[str, Any] | None = None
        self._plain: list[str] = []
        self._traceback: list[str] = []
        self._tracing = False

    def feed(self, line: str) -> str | None:
        """The line to show as it is, or ``None`` when it is part of an error."""
        if self._tracing or line == _TRACEBACK:
            self._traceback.append(line)
            # Frames are indented; the first line that is not names the exception and ends it.
            self._tracing = line == _TRACEBACK or not line or line[0].isspace()
        elif line.startswith(ERROR_FIELDS_PREFIX):
            try:
                self._fields = json.loads(line.removeprefix(ERROR_FIELDS_PREFIX))
            except json.JSONDecodeError:
                return line
        elif line.startswith(_ERROR_PREFIX):
            self._plain.append(line.removeprefix(_ERROR_PREFIX))
        else:
            return line
        return None

    def finish(self) -> str:
        """The explanation of the error read, ``""`` when there was none."""
        fields = self._fields
        if fields is None and self._traceback:
            last = next((line for line in reversed(self._traceback) if line.strip()), "")
            fields = {"category": "internal", "message": last.strip()}
        if fields is None and self._plain:
            fields = {"category": "internal", "message": " ".join(self._plain)}
        self._fields, self._plain, self._traceback, self._tracing = None, [], [], False
        return "" if fields is None else explain_fields(fields)


def explain(text: str) -> str:
    """``text``, a command's whole error output, with its errors explained."""
    reader = ErrorReader()
    kept = [line for raw in text.splitlines() if (line := reader.feed(raw)) is not None]
    explanation = reader.finish()
    return "\n".join([*kept, explanation] if explanation else kept)


def ask_for_error_fields(process: QProcess) -> None:
    """Have the command ``process`` will start print its errors' fields too."""
    from PySide6.QtCore import QProcessEnvironment

    environment = QProcessEnvironment.systemEnvironment()
    environment.insert(ERROR_FIELDS_ENV, "1")
    process.setProcessEnvironment(environment)


def ended(code: int) -> str:
    """How a command ended, in words."""
    key = {0: "gui.ended.done", 10: "gui.ended.tests_failed", 11: "gui.ended.coverage"}.get(code, "gui.ended.failed")
    return text_for(key)

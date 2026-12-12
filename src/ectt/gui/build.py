"""Build progress and compiler diagnostics without Qt (DSN-GUI-040, TOOL-UIX-090).

The build is the ``build-run`` operation; this module makes its command from the form, reads its
report, and finds the source line a diagnostic points at.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from ectt.api.catalogue import default_catalogue
from ectt.bld.diagnostics import BuildDiagnostic
from ectt.gui.commandline import build_argv, missing_required

__all__ = ["BuildReport", "build_command", "missing_fields", "parse_report", "source_excerpt"]

_OPERATION = "build-run"
_MAX_SOURCE_BYTES = 2 * 1024 * 1024


def build_command(values: dict[str, str | bool]) -> list[str]:
    """``ectt`` arguments for a build with the form ``values`` (keyed by option name)."""
    return build_argv(default_catalogue().get(_OPERATION), values)


def missing_fields(values: dict[str, str | bool]) -> list[str]:
    return missing_required(default_catalogue().get(_OPERATION), values)


@dataclass(frozen=True)
class BuildReport:
    """What ``build-run`` printed: the outcome and, on a failed build, why."""

    outcome: str
    diagnostics: tuple[BuildDiagnostic, ...]
    raw: tuple[str, ...]


def parse_report(output: str) -> BuildReport | None:
    """The report in ``output``, or ``None`` when there is none (the command refused to run)."""
    try:
        data = json.loads(output)
        structured = tuple(BuildDiagnostic(**d) for d in data["structured_diagnostics"])
        return BuildReport(str(data["outcome"]), structured, tuple(str(line) for line in data["diagnostics"]))
    except (json.JSONDecodeError, KeyError, TypeError):
        return None


def source_excerpt(root: str, diagnostic: BuildDiagnostic) -> tuple[str, str]:
    """``(text of the file, problem)`` for the diagnostic's file; a problem means nothing to show.

    A relative path is under ``root`` (the directory the build ran in).
    """
    if not diagnostic.file:
        return "", "no_file"
    path = Path(diagnostic.file)
    if not path.is_absolute():
        path = Path(root) / path
    try:
        if not path.is_file():
            return "", "not_found"
        if path.stat().st_size > _MAX_SOURCE_BYTES:
            return "", "too_large"
        return path.read_text(encoding="utf-8", errors="replace"), ""
    except OSError:
        return "", "not_found"

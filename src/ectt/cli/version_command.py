"""``version``: the tool's identity on request (TOOL-INS-110).

Satisfies: TOOL-INS-110.
"""

from __future__ import annotations

import argparse
import importlib.metadata
import re
from typing import TextIO

from ectt.cli.exit_codes import EXIT_SUCCESS
from ectt.core.determinism import canonical_json
from ectt.core.provenance import version_report

__all__ = [
    "HANDLERS",
    "run_version_command",
]


def _runtime_dependencies() -> dict[str, str]:
    """Installed versions of the declared requirements, optional extras excluded."""
    try:
        declared = importlib.metadata.requires("ectt") or []
    except importlib.metadata.PackageNotFoundError:
        return {}
    found: dict[str, str] = {}
    for requirement in declared:
        name = re.match(r"[A-Za-z0-9_.-]+", requirement)
        if name is None or "extra ==" in requirement:
            continue
        try:
            found[name.group()] = importlib.metadata.version(name.group())
        except importlib.metadata.PackageNotFoundError:
            found[name.group()] = "unknown"
    return found


def run_version_command(args: argparse.Namespace, stdout: TextIO) -> int:
    """Print the version report."""
    stdout.write(canonical_json(version_report(dependencies=_runtime_dependencies())))
    return EXIT_SUCCESS


HANDLERS = {
    "version": run_version_command,
}

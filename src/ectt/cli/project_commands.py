"""Commands over a project store.

``project-check`` reports stored references that no longer resolve
(TOOL-PRJ-090).

Satisfies: TOOL-PRJ-090, TOOL-CIC-010.
"""

from __future__ import annotations

import argparse
from dataclasses import asdict
from typing import TextIO

from ectt.cli.exit_codes import EXIT_SUCCESS, EXIT_TOOL_ERROR
from ectt.core.determinism import canonical_json
from ectt.prj.project import Project

__all__ = [
    "HANDLERS",
    "run_project_check_command",
]


def run_project_check_command(args: argparse.Namespace, stdout: TextIO) -> int:
    """Print the dangling references; fail when a required one is among them."""
    found = Project.open(args.root).dangling_references()
    stdout.write(canonical_json({"dangling_references": [asdict(reference) for reference in found]}))
    return EXIT_TOOL_ERROR if any(reference.required for reference in found) else EXIT_SUCCESS


HANDLERS = {
    "project-check": run_project_check_command,
}

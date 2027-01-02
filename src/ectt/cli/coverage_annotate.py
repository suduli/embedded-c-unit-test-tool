# implements: TOOL-UIX-250
"""``coverage-annotate``: the per-line coverage status of one unit in one environment, as JSON.

Each instrumented line is ``covered``, ``partial`` (executed, but a block of it was not),
``uncovered``, or ``justified``: not run, and a justification recorded for what was compiled covers it
(``justification-add``). ``justifications`` is ``recorded`` when the unit has any, lines or conditions,
``invalidated`` names those that no longer apply because the source, an included file, a build flag or the way it
is compiled changed,
and ``unverifiable`` those not counted because what was compiled cannot be told (``problems`` says so).
When the unit has no current coverage, or its source file is missing, there are no lines and ``reason``
says why. Coverage measured before the source changed is left out, as the tree leaves it out, and ``stale``
says so when current coverage exists beside it.
"""

from __future__ import annotations

import argparse
from typing import TextIO

from ectt.cli.errors import CliError
from ectt.cli.exit_codes import EXIT_SUCCESS
from ectt.core.determinism import canonical_json
from ectt.core.text import message as text_for
from ectt.prj.project import Project
from ectt.rep.tree import environment_units, unit_annotation

__all__ = ["COVERAGE_ANNOTATE_COMMAND", "HANDLERS"]

COVERAGE_ANNOTATE_COMMAND = "coverage-annotate"


def run_coverage_annotate_command(args: argparse.Namespace, stdout: TextIO) -> int:
    """Print the per-line status of ``--unit`` in ``--environment`` of the project at ``--root``."""
    project = Project.open(args.root)
    units = environment_units(project, args.environment)
    if units is None:
        raise CliError(
            text_for("cli.coverage_annotate.unknown_environment", environment=args.environment),
            reason="unknown_environment",
        )
    if args.unit not in units:
        raise CliError(
            text_for("cli.coverage_annotate.unknown_unit", unit=args.unit, environment=args.environment),
            reason="unknown_unit",
        )
    result = unit_annotation(project, args.environment, args.unit)
    stdout.write(
        canonical_json(
            {
                "environment": result.environment,
                "unit": result.unit,
                "file": result.file,
                "measured": result.measured,
                "reason": result.reason,
                "stale": result.stale,
                "justifications": "recorded" if result.justified else "not_recorded",
                "invalidated": list(result.invalidated),
                "unverifiable": list(result.unverifiable),
                "lines": [line.to_dict() for line in result.lines],
                "problems": list(result.problems),
            }
        )
    )
    return EXIT_SUCCESS


HANDLERS = {COVERAGE_ANNOTATE_COMMAND: run_coverage_annotate_command}

# implements: TOOL-UIX-300, TOOL-UIX-010
"""``report-generate``: a report of the latest results of an environment or one unit.

It is written to the ``reports`` folder of that environment under the project's output folder, and
the path is printed as JSON with the counts the report holds and why it is partial.
"""

from __future__ import annotations

import argparse
from typing import TextIO

from ectt.cli.errors import CliError
from ectt.cli.exit_codes import EXIT_SUCCESS
from ectt.core.determinism import canonical_json
from ectt.core.text import message as text_for
from ectt.prj.project import Project
from ectt.rep.scope_report import REPORT_SUFFIXES, build_scope_report
from ectt.rep.tree import environment_units, output_root_of, unit_key

__all__ = ["HANDLERS", "REPORT_GENERATE_COMMAND"]

REPORT_GENERATE_COMMAND = "report-generate"


def run_report_generate_command(args: argparse.Namespace, stdout: TextIO) -> int:
    """Write one report of ``--kind`` for ``--environment``, or for its ``--unit``, and print where."""
    project = Project.open(args.root)
    units = environment_units(project, args.environment)
    if units is None:
        raise CliError(
            text_for("cli.coverage_annotate.unknown_environment", environment=args.environment),
            reason="unknown_environment",
        )
    unit = args.unit or ""
    if unit and unit not in units:
        raise CliError(
            text_for("cli.coverage_annotate.unknown_unit", unit=unit, environment=args.environment),
            reason="unknown_unit",
        )
    if args.kind not in REPORT_SUFFIXES:
        raise CliError(
            text_for("cli.report.unknown_kind", kind=args.kind, kinds=", ".join(REPORT_SUFFIXES)),
            reason="unknown_kind",
        )
    report = build_scope_report(project, args.environment, unit, args.kind)
    if report is None:
        raise CliError(text_for("cli.report.nothing", kind=args.kind), reason="nothing_to_report")
    name = (f"{unit_key(unit)}-latest" if unit else "environment") + REPORT_SUFFIXES[args.kind]
    path = output_root_of(project) / args.environment / "reports" / name
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(report.data)
    except OSError as exc:
        raise CliError(text_for("cli.report.not_written", path=path, why=exc), reason="not_written") from exc
    stdout.write(
        canonical_json(
            {
                "report": str(path),
                "kind": args.kind,
                "tests": report.counts,
                "partial": report.partial,
                "notes": report.notes,
            }
        )
    )
    return EXIT_SUCCESS


HANDLERS = {REPORT_GENERATE_COMMAND: run_report_generate_command}

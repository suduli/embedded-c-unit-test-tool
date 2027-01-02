# implements: TOOL-COV-140, TOOL-COV-150, TOOL-UIX-290
"""``justification-add``: record why an uncovered line or condition cannot be covered by test.

The construct has to be uncovered in the unit's current coverage, merged over the environment's runs as the
tree merges it: covered, unmeasured, stale and unknown are all refused. The record is bound to what that
coverage was compiled from (``build_digest``), refused when it cannot be told, and is written to
``coverage/justifications.yaml``. ``justified`` is never counted as covered.

A condition is named as ``coverage-run`` shows it: its decision's line and expression, and the condition's
index from 0. That needs the analysis model of this source, and GCC 14 coverage.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from typing import TextIO

from ectt.ana.persist import read_analysis_model
from ectt.cli.errors import CliError
from ectt.cli.exit_codes import EXIT_SUCCESS
from ectt.core.text import message as text_for
from ectt.cov.justification import Justification
from ectt.cov.justification_store import (
    STORE,
    add_justification,
    justification_id,
)
from ectt.cov.mcdc import measure_mcdc
from ectt.cov.model import GcovDocument, GcovFile
from ectt.prj.project import Project
from ectt.rep.tree import (
    CHANGED_SINCE_RUN,
    build_digest,
    environment_units,
    unit_annotation,
    unit_coverage,
)

__all__ = ["HANDLERS", "JUSTIFICATION_ADD_COMMAND"]

JUSTIFICATION_ADD_COMMAND = "justification-add"


def _number(text: str, least: int, message: str, code: str) -> int:
    try:
        value = int(text)
    except ValueError:
        value = -1
    if value < least:
        raise CliError(message, reason=code)
    return value


def _uncovered_condition(project: Project, args: argparse.Namespace, line: int, index: int) -> str:
    """The function of the named condition, after checking that an outcome of it was not shown."""
    if not args.analysis:
        raise CliError(text_for("cli.justification.analysis_required"), reason="analysis_required")
    model = read_analysis_model(args.analysis)
    unit = next((u for u in model.units if u.path.replace("\\", "/") == args.unit), None)
    if unit is None:
        raise CliError(text_for("cli.justification.unit_not_analysed", unit=args.unit), reason="unknown_unit")
    now = hashlib.sha256((project.root / args.unit).read_bytes()).hexdigest()
    if not any(i.path.replace("\\", "/") == args.unit and i.digest == now for i in model.provenance.inputs):
        raise CliError(text_for("cli.justification.stale_analysis", unit=args.unit), reason="stale_analysis")
    coverage = unit_coverage(project, args.environment, args.unit, [])
    numbered = tuple(coverage.lines[number] for number in sorted(coverage.lines))
    measured = measure_mcdc(
        GcovDocument("", "", "", (GcovFile(file=args.unit, lines=numbered),)), args.unit, decisions=unit.decisions
    )
    if measured.status != "measured":
        raise CliError(text_for("cli.justification.unmeasured", reason=measured.reason), reason="unmeasured")
    found = [d for d in measured.decisions if d.line == line and d.expression == args.expression]
    if len(found) > 1:
        named = text_for("cli.justification.ambiguous_construct", line=line, expression=args.expression)
        raise CliError(named, reason="ambiguous_construct")
    if not found:
        for skipped in measured.unmeasured:
            if skipped.line == line and skipped.expression == args.expression:
                raise CliError(text_for("cli.justification.unmeasured", reason=skipped.reason), reason="unmeasured")
    if not found or index >= len(found[0].conditions):
        raise CliError(text_for("cli.justification.not_in_coverage"), reason="not_in_coverage")
    decision, condition = found[0], found[0].conditions[index]
    seen = (condition.seen_true, condition.seen_false)
    if decision.covered == decision.total or seen == (True, True):
        raise CliError(text_for("cli.justification.not_uncovered", status="covered"), reason="not_uncovered")
    if None in seen:
        raise CliError(text_for("cli.justification.unknown_outcome"), reason="unknown_outcome")
    return decision.function or ""


def run_justification_add_command(args: argparse.Namespace, stdout: TextIO) -> int:
    """Check the construct is uncovered now, then record it."""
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
    line = _number(args.line, 1, text_for("cli.justification.invalid_line", value=args.line), "invalid_line")
    if (args.condition is None) != (args.expression is None):
        raise CliError(
            text_for("cli.justification.condition_needs_expression"), reason="condition_needs_expression"
        )
    index = None
    if args.condition is not None:
        bad = text_for("cli.justification.invalid_condition", value=args.condition)
        index = _number(args.condition, 0, bad, "invalid_condition")
    for name in ("author", "rationale"):
        if not getattr(args, name).strip():
            raise CliError(text_for("cli.justification.blank", field=name), reason="missing_justification_field")

    annotation = unit_annotation(project, args.environment, args.unit)
    if not annotation.measured:
        raise CliError(
            text_for("cli.justification.no_coverage", reason=annotation.reason), reason=annotation.reason
        )
    function = ""
    if index is None:
        status = next((entry.status for entry in annotation.lines if entry.line_number == line), None)
        if status is None:
            raise CliError(text_for("cli.justification.not_in_coverage"), reason="not_in_coverage")
        if status == "justified":
            raise CliError(text_for("cli.justification.already"), reason="already_justified")
        if status != "uncovered":
            raise CliError(text_for("cli.justification.not_uncovered", status=status), reason="not_uncovered")
    else:
        function = _uncovered_condition(project, args, line, index)

    digest = build_digest(project, args.unit, unit_coverage(project, args.environment, args.unit, []).documents)
    if digest in ("", CHANGED_SINCE_RUN):
        raise CliError(text_for("cli.justification.build_unknown"), reason="build_unknown")
    record = Justification(
        id=justification_id(args.unit, line, index, args.expression or "", digest),
        file=args.unit,
        start_line=line,
        end_line=line,
        author=args.author.strip(),
        date=args.date,
        rationale=args.rationale.strip(),
        source_digest=digest,
        condition=index,
        expression=args.expression or "",
        function=function,
    )
    add_justification(project, record)
    # ASCII, as coverage-run prints: a redirected output takes the code page on Windows, and failing here would
    # report a record that is already written as not made.
    stdout.write(json.dumps({"justification": record.to_dict(), "store": STORE}, indent=2, sort_keys=True) + "\n")
    return EXIT_SUCCESS


HANDLERS = {JUSTIFICATION_ADD_COMMAND: run_justification_add_command}

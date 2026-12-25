# implements: TOOL-REP-070, TOOL-REP-090, TOOL-REP-100, TOOL-COV-060
"""Report renderers over the single intermediate model (WP-REP-01, WP-REP-06).

Two formats — plain text and JSON — both consume only the model's
``test_statuses``, ``coverage_figures`` and ``provenance_facts`` accessors.
No renderer computes a status, a figure, or a provenance fact from anything
else, so renderers cannot disagree (TOOL-REP-090), and each renderer is a
pure function of the model content: identical inputs render byte-identical
output (TOOL-REP-100). The report-creation timestamp (``model.generated_at``)
is excluded; the execution timestamp is model content (TOOL-REP-070) and
renders like any other fact.

Derived ratios (percentages) are not rendered: the model carries raw
counters only, so no renderer owns a rounding policy.

Optional marks (TOOL-ATG-070): callers may pass data-driven test cases; the
renderers then show each test's machine-generated/unreviewed mark through
:func:`ectt.atg.lifecycle.format_mark` and summarise them through
:func:`ectt.atg.lifecycle.report_marks`. Only these narrow functions are
imported from ``ectt.atg`` — rep takes no other dependency on it. Without
cases the output is byte-identical to the unmarked report.

MC/DC (TOOL-COV-060): callers may pass a measured :class:`ectt.cov.mcdc.McdcResult`;
the report then states the form and mechanism on one line (the per-decision detail
is the HTML report's). Without it the output is unchanged.

Satisfies: TOOL-REP-070, TOOL-REP-090, TOOL-REP-100, TOOL-ATG-070, TOOL-COV-060.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import TYPE_CHECKING

from ectt.atg.lifecycle import format_mark, report_marks
from ectt.core.determinism import canonical_json, canonical_text
from ectt.rep.model import ReportModel
from ectt.rep.output_text import refuse_characters

if TYPE_CHECKING:
    from ectt.cov.mcdc import McdcResult
    from ectt.tcm.datacases import DataDrivenTestCase

__all__ = [
    "mcdc_detail",
    "mcdc_statement",
    "render_json",
    "render_text",
]

#: Control characters a terminal acts on: C0 except the report's own
#: separators (line feed, tab), DEL and the C1 set. Written verbatim, an ESC
#: or NUL in an identifier executes when the report is printed on a terminal.
#: The JSON renderer needs no equivalent: canonical JSON escapes every such
#: character inside its strings.
_TERMINAL_ILLEGAL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\x80-\x9f]")


def _plain(value: str, what: str) -> str:
    """Return ``value`` after refusing what a terminal would act on."""
    refuse_characters(
        value,
        what,
        forbidden=_TERMINAL_ILLEGAL,
        reason="text_illegal_character",
        problem="a control character",
        carrier="the plain-text report",
    )
    return value


def mcdc_statement(result: McdcResult) -> str:
    """The one line every report format carries for MC/DC (TOOL-COV-060).

    It names the form, the compiler mechanism and whether the result was measured.
    """
    form = _plain(result.form, "MC/DC form")
    mechanism = _plain(result.mechanism, "MC/DC mechanism")
    return f"mcdc: form={form}; mechanism={mechanism}; status={result.status}"


_SHOWN = {True: "shown", False: "not shown", None: "unknown"}


def _one_line(value: str | None, what: str) -> str:
    return _plain(" ".join((value or "").split()), what)


def mcdc_detail(result: McdcResult) -> list[str]:
    """The per-decision lines of the text and PDF reports (TOOL-REP-050).

    Source text comes last on each line, so a cut PDF line keeps the figures.
    """
    if result.status != "measured":
        reason = _one_line(result.reason or "the result states no reason", "MC/DC reason")
        return [f"mcdc unmeasured: {reason}"]
    inventory = (
        "decision inventory complete" if result.complete else
        "decision inventory incomplete: some decisions have no record" if result.decisions_known else
        "decision inventory unavailable"
    )
    lines = [f"mcdc outcomes: {result.covered}/{result.total}; {inventory}"]
    for decision in result.decisions:
        function = _one_line(decision.function or "unknown function", "function name")
        expression = _one_line(decision.expression or "unknown expression", "decision expression")
        lines.append(
            f"  decision {function}:{decision.line}: {decision.covered}/{decision.total}"
            f" outcomes shown: {expression}"
        )
        lines.extend(
            f"    condition {status.index}: true={_SHOWN[status.seen_true]},"
            f" false={_SHOWN[status.seen_false]}: "
            + _one_line(status.expression or f"condition {status.index}", "condition expression")
            for status in decision.conditions
        )
    for skipped in result.unmeasured:
        function = _one_line(skipped.function, "function name")
        expression = _one_line(skipped.expression or "unknown expression", "decision expression")
        lines.append(f"  decision {function}:{skipped.line} not recorded: {skipped.reason}: {expression}")
        lines.append(f"    {_one_line(skipped.detail, 'unmeasured decision reason')}")
    return lines


def render_text(
    model: ReportModel,
    *,
    cases: Sequence[DataDrivenTestCase] = (),
    mcdc: McdcResult | None = None,
) -> str:
    """Render the model as a deterministic plain-text summary.

    ``cases`` (optional) carries data-driven test cases whose marks are shown
    per test via :func:`format_mark` and summarised via :func:`report_marks`.
    ``mcdc`` (optional) adds the MC/DC statement line (:func:`mcdc_statement`)
    and the per-decision lines (:func:`mcdc_detail`).

    The text format has no escaping, so every identifier and fact it writes
    verbatim is first refused when it carries a control character a terminal
    would act on (``text_illegal_character``), before anything is written.
    """
    statuses = model.test_statuses()
    figures = model.coverage_figures()
    facts = model.provenance_facts()
    marks = report_marks(cases)
    cases_by_id = {case.case_id: case for case in cases}

    counts: dict[str, int] = dict.fromkeys(sorted(set(statuses.values())), 0)
    for status in statuses.values():
        counts[status] += 1
    summary = " ".join(f"{status}={counts[status]}" for status in sorted(counts))

    lines = [
        f"ectt report {_plain(model.run_id, 'run id')}",
        f"partial: {'yes' if model.partial else 'no'}",
        f"tests: {len(statuses)} {summary}".rstrip(),
    ]
    lines.extend(f"{key}: {_plain(facts[key], f'provenance fact {key!r}')}" for key in sorted(facts))
    for test_id in sorted(statuses):
        written = _plain(test_id, "test id")
        case = cases_by_id.get(test_id)
        if case is None:
            lines.append(f"TEST {written} {statuses[test_id]}")
        else:
            lines.append(f"TEST {written} {statuses[test_id]} [{format_mark(case)}]")
    if marks["cases"]:
        lines.append(
            f"marks: machine_generated={marks['machine_generated']}"
            f" unreviewed_expectations={marks['unreviewed_expectations']}"
        )
    if mcdc is not None:
        lines.append(mcdc_statement(mcdc))
        lines.extend(mcdc_detail(mcdc))
    lines.append(f"coverage: {len(figures)} units")
    lines.extend(
        f"COVERAGE {_plain(unit, 'coverage unit id')} {figures[unit][0]}/{figures[unit][1]}"
        for unit in sorted(figures)
    )
    return canonical_text("\n".join(lines))


def render_json(
    model: ReportModel,
    *,
    cases: Sequence[DataDrivenTestCase] = (),
    mcdc: McdcResult | None = None,
) -> str:
    """Render the model as deterministic canonical JSON.

    With ``cases`` the marks summary (``report_marks`` shape) is included
    under ``marks``; without cases the document carries no ``marks`` key.
    With ``mcdc`` the form, mechanism and status are included under ``mcdc``.
    """
    statuses = model.test_statuses()
    figures = model.coverage_figures()
    facts = model.provenance_facts()
    marks = report_marks(cases)
    cases_by_id = {case.case_id: case for case in cases}
    view: dict[str, object] = {
        "coverage": [
            {"covered": figures[unit][0], "total": figures[unit][1], "unit": unit}
            for unit in sorted(figures)
        ],
        "partial": model.partial,
        "run_id": model.run_id,
        "tests": [
            (
                {"id": test_id, "mark": format_mark(cases_by_id[test_id]), "status": statuses[test_id]}
                if test_id in cases_by_id
                else {"id": test_id, "status": statuses[test_id]}
            )
            for test_id in sorted(statuses)
        ],
    }
    if facts:
        view["provenance"] = facts
    if marks["cases"]:
        view["marks"] = marks
    if mcdc is not None:
        view["mcdc"] = {"form": mcdc.form, "mechanism": mcdc.mechanism, "status": mcdc.status}
    return canonical_json(view)

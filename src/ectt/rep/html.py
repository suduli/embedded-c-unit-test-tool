# implements: TOOL-REP-030, TOOL-REP-040
"""Human-readable HTML report combining test results and annotated source (WP-REP-03).

The renderer consumes only the model's ``test_statuses``,
``coverage_figures`` and ``provenance_facts`` accessors — the same single
source as every other renderer (TOOL-REP-090) — plus the per-line annotation
produced by ``ectt.cov.justification.annotate_coverage`` (TOOL-REP-040: the
annotated source shows per-line coverage status, including ``justified``
lines carrying their owning justification id). It is a pure function of its
inputs: identical inputs render byte-identical output (TOOL-REP-100), the
model's ``generated_at`` is excluded, all dynamic text is HTML-escaped, and
the page is self-contained (no external assets, no wall-clock, no network).

Text that escaping cannot protect is refused with a named reason before
anything is written (``ectt.rep.output_text``): NUL, and text that cannot be
written as UTF-8. A consumer is never left to find a page that does not show
what was written.

Satisfies: TOOL-REP-030, TOOL-REP-040, TOOL-REP-090, TOOL-REP-100.
"""

from __future__ import annotations

import html
import re
from collections.abc import Collection, Mapping, Sequence
from typing import TYPE_CHECKING

from ectt.atg.lifecycle import format_mark, report_marks
from ectt.core.determinism import canonical_text
from ectt.core.text import message as text_for
from ectt.cov.justification import AnnotatedCoverage, Justification
from ectt.cov.mcdc import McdcResult
from ectt.cov.model import MetricTotals
from ectt.rep.model import ModifiedCopy, ReportModel
from ectt.rep.output_text import describe, refuse_characters

if TYPE_CHECKING:
    from ectt.tcm.datacases import DataDrivenTestCase

__all__ = [
    "render_html",
]

#: Per-line CSS classes; the fixed vocabulary mirrors LINE_STATUSES.
_LINE_CLASSES = ("covered", "partial", "uncovered", "justified")

#: The fixed wording for a condition's direction (TOOL-COV-070). ``False``
#: means the condition was not SHOWN to decide the outcome with that value —
#: it may well have had it, masked; the page never says "never". ``None``
#: means the direction is not known from the records.
_DIRECTION_WORDS = {True: "shown", False: "not shown", None: "unknown"}

#: NUL: an HTML parser replaces it with a replacement character, so the page
#: would not show what was written, and it makes the file binary to the tools
#: that read it.
_NUL = re.compile("\x00")

_STATUS_BADGE = {
    "pass": "pass",
    "fail": "fail",
    "error": "error",
    "timeout": "error",
    "not_run": "skipped",
}


def _e(text: str, what: str = "text") -> str:
    """Escape dynamic text for HTML body and attribute context.

    Escaping protects the page from the markup and the quotes in the text. A
    carriage return is written as a character reference: written literally it
    would be turned into a line feed when the page's line endings are
    normalised, and an HTML parser does the same.

    What escaping cannot protect is refused with a named reason rather than
    written: NUL (``html_illegal_character``) and text that cannot be written
    as UTF-8 (``unencodable_text``).
    """
    refuse_characters(
        text,
        what,
        forbidden=_NUL,
        reason="html_illegal_character",
        problem="NUL",
        carrier="an HTML report",
    )
    return html.escape(str(text), quote=True).replace("\r", "&#13;")


def render_html(
    model: ReportModel,
    annotated: AnnotatedCoverage,
    sources: Mapping[str, str],
    *,
    cases: Sequence[DataDrivenTestCase] = (),
    mcdc: McdcResult | None = None,
    coverage_metrics: Mapping[str, Mapping[str, MetricTotals]] | None = None,
    justifications: Sequence[tuple[Justification, str]] = (),
) -> str:
    """Render the combined HTML report (TOOL-REP-030/TOOL-REP-040).

    ``annotated`` carries per-line statuses (from the coverage backend);
    ``sources`` maps a file path to its source text. A file annotated but
    without supplied source is listed under "source not available" — surfaced,
    never silently omitted. ``cases`` (optional) adds the machine-generated /
    unreviewed marks section (TOOL-ATG-070); without cases the section is
    absent and the output is byte-identical to the unmarked report.
    ``mcdc`` (optional) adds the per-decision MC/DC detail section
    (TOOL-REP-050) with the result's form and mechanism stated (TOOL-COV-060);
    a condition's directions are worded "shown" / "not shown" / "unknown" —
    never "was never true", which the records cannot establish.
    ``coverage_metrics`` supplies independently named counters for a coverage-only
    report. Legacy report-model counters keep their original metric semantics.
    ``justifications`` pairs each record with ``valid`` or ``invalidated``: they are
    listed with author, date and rationale, and a valid one of a condition marks that
    condition in the MC/DC detail. No figure counts them (TOOL-COV-140).

    Text carrying NUL, or text that cannot be written as UTF-8, is refused
    with a named reason (``html_illegal_character``, ``unencodable_text``). A
    refused source line is named by its location only, never quoted.
    """
    statuses = model.test_statuses()
    figures = model.coverage_figures()
    facts = model.provenance_facts()
    run_what = f"run id {describe(model.run_id)}"

    counts: dict[str, int] = dict.fromkeys(sorted(set(statuses.values())), 0)
    for status in statuses.values():
        counts[status] += 1

    out: list[str] = [
        "<!DOCTYPE html>",
        "<html lang=\"en\">",
        "<head>",
        "<meta charset=\"utf-8\" />",
        '<meta name="viewport" content="width=device-width, initial-scale=1" />',
        f"<title>{_e(f'ectt report {model.run_id}', run_what)}</title>",
        "<style>",
        ":root{color-scheme:light dark;--bg:#fff;--fg:#172033;--line:#627086;--panel:#eef2f7}",
        "body{font:1rem/1.6 system-ui,sans-serif;margin:clamp(1rem,4vw,3rem);background:var(--bg);color:var(--fg)}",
        "h1,h2,h3{line-height:1.25}h2{margin-top:2rem}table{border-collapse:collapse;max-width:100%;margin:1rem 0}",
        "td,th{border:1px solid var(--line);padding:.45rem .8rem;text-align:left;overflow-wrap:anywhere}th{background:var(--panel)}",
        ".covered{background:#cfc}.partial{background:#ffc}.uncovered{background:#fcc}.justified{background:#ccf}",
        ".covered,.partial,.uncovered,.justified{color:#172033}",
        ".justified::after{content:' [justified]';font-size:0.8em}",
        ".pass{color:#060}.fail{color:#900}.error{color:#900}.skipped{color:#990}",
        "pre{overflow:auto;padding:1rem;background:var(--panel)}code.ln{display:inline-block;width:4rem;color:var(--fg)}",
        ".mcdc-note{display:inline-block;margin-left:1rem;font:0.85rem system-ui,sans-serif;border:1px solid currentColor;padding:0 .3rem}",
        "@media(prefers-color-scheme:dark){:root{--bg:#121925;--fg:#f3f5f8;--line:#a1aec0;--panel:#222f43}.pass{color:#8ef0a3}.fail,.error{color:#ffb4b4}.skipped{color:#ffe399}}",
        "</style>",
        "</head>",
        "<body>",
        f"<h1>ectt report {_e(model.run_id, run_what)}</h1>",
        f"<p>partial: {'yes' if model.partial else 'no'}</p>",
        f"<p>{_e(text_for('rep.html.run_completeness'))}</p>",
    ]
    if statuses:
        out.extend(["<h2>Summary</h2>", "<table><tr><th>status</th><th>count</th></tr>"])
        out.extend(f"<tr><td>{_e(status)}</td><td>{counts[status]}</td></tr>" for status in sorted(counts))
        out.append("</table>")
    else:
        out.append(f"<p>{_e(text_for('rep.html.no_tests'))}</p>")
    if facts:
        out.append("<table><tr><th>fact</th><th>value</th></tr>")
        out.extend(
            f"<tr><td>{_e(key)}</td><td>{_e(facts[key], f'provenance fact {key}')}</td></tr>"
            for key in sorted(facts)
        )
        out.append("</table>")


    if statuses:
        out.append("<h2>Tests</h2>")
        out.append("<table><tr><th>test</th><th>status</th></tr>")
        out.extend(
            f'<tr><td>{_e(test_id, f"test id {describe(test_id)}")}</td>'
            f'<td class="{_e(_STATUS_BADGE[statuses[test_id]])}">{_e(statuses[test_id])}</td></tr>'
            for test_id in sorted(statuses)
        )
        out.append("</table>")

    marks = report_marks(cases)
    if marks["cases"]:
        out.append("<h2>Marks</h2>")
        out.append(
            f"<p>machine_generated={marks['machine_generated']}"
            f" unreviewed_expectations={marks['unreviewed_expectations']}</p>"
        )
        out.append("<table><tr><th>case</th><th>mark</th></tr>")
        out.extend(
            f'<tr><td>{_e(case.case_id, f"case id {describe(case.case_id)}")}</td>'
            f'<td>{_e(format_mark(case), f"mark of case {describe(case.case_id)}")}</td></tr>'
            for case in sorted(cases, key=lambda c: c.case_id)
        )
        out.append("</table>")

    out.append("<h2>Coverage</h2>")
    has_coverage_rows = bool(coverage_metrics if coverage_metrics is not None else figures)
    if not has_coverage_rows:
        out.append(f"<p>{_e(text_for('rep.html.no_coverage'))}</p>")
    elif coverage_metrics is not None:
        out.append("<table><tr><th>unit</th><th>metric</th><th>covered</th><th>total</th><th>percentage</th></tr>")
        labels = {kind: text_for(f"rep.html.metric.{kind}") for kind in ("lines", "branches", "functions")}
        for unit in sorted(coverage_metrics):
            for kind, label in labels.items():
                metric = coverage_metrics[unit].get(kind)
                if metric is not None:
                    out.append(
                        f"<tr><td>{_e(unit)}</td><td>{label}</td><td>{metric.covered}</td>"
                        f"<td>{metric.total if metric.total is not None else '—'}</td>"
                        f"<td>{_percentage(metric.covered, metric.total)}</td></tr>"
                    )
    else:
        out.append("<table><tr><th>unit</th><th>covered</th><th>total</th><th>percentage</th></tr>")
        out.extend(
            f'<tr><td>{_e(unit, f"coverage unit {describe(unit)}")}</td>'
            f"<td>{figures[unit][0]}</td><td>{figures[unit][1]}</td>"
            f"<td>{_percentage(*figures[unit])}</td></tr>"
            for unit in sorted(figures)
        )
    if has_coverage_rows:
        out.append("</table>")

    if mcdc is not None:
        justified = {
            (record.start_line, record.expression, record.condition)
            for record, state in justifications
            if state == "valid" and record.condition is not None
        }
        out.extend(_mcdc_section(mcdc, justified))
    if justifications:
        out.extend(_justification_section(justifications))
    if model.modified_copies:
        out.extend(_modified_copy_section(model.modified_copies))

    annotated_by_path = {file.file: file for file in annotated.files}
    mcdc_notes = _mcdc_line_notes(mcdc)
    missing_sources = [path for path in sorted(annotated_by_path) if path not in sources]

    out.append("<h2>Annotated source</h2>")
    out.append(f"<p>{_e(text_for('rep.html.line_legend'))}</p>")
    for path in sorted(annotated_by_path):
        if path not in sources:
            continue
        file_what = f"annotated file {describe(path)}"
        source_lines = sources[path].replace("\r\n", "\n").replace("\r", "\n").split("\n")
        line_map = {line.line_number: line for line in annotated_by_path[path].lines}
        out.append(f"<h3>{_e(path, file_what)}</h3>")
        out.append("<pre>")
        for number, text in enumerate(source_lines, start=1):
            entry = line_map.get(number)
            # A source line is user content: if it is refused, the message
            # names where it is and never quotes it.
            line_what = f"source line {number} of {file_what}"
            id_what = f"justification id at line {number} of {file_what}"
            if entry is None:
                out.append(f'<code class="ln">{_e(str(number))}</code>{_e(text, line_what)}')
            else:
                assert entry.status in _LINE_CLASSES
                out.append(
                    f'<code class="ln">{_e(str(number))}</code>'
                    f'<span class="{_e(entry.status)}" title="{_e(entry.justification_id or "", id_what)}">{_e(text, line_what)}</span>'
                    + mcdc_notes.get((path, number), "")
                )
        # annotation lines beyond the supplied source text remain visible
        max_source = len(source_lines)
        for number in sorted(n for n in line_map if n > max_source):
            entry = line_map[number]
            id_what = f"justification id at line {number} of {file_what}"
            out.append(
                f'<code class="ln">{_e(str(number))}</code>'
                f'<span class="{_e(entry.status)}" title="{_e(entry.justification_id or "", id_what)}"></span>'
                + mcdc_notes.get((path, number), "")
            )
        out.append("</pre>")

    if missing_sources:
        out.append("<h2>Source not available</h2>")
        out.append("<ul>")
        out.extend(f"<li>{_e(path, f'annotated file {describe(path)}')}</li>" for path in missing_sources)
        out.append("</ul>")

    out.append("</body>")
    out.append("</html>")
    return canonical_text("\n".join(out))


def _percentage(covered: int, total: int | None) -> str:
    return f"{100 * covered / total:.1f}%" if total else _e(text_for("rep.html.not_applicable"))


def _mcdc_line_notes(result: McdcResult | None) -> dict[tuple[str, int], str]:
    if result is None or result.status != "measured":
        return {}
    totals: dict[int, tuple[int, int]] = {}
    for decision in result.decisions:
        covered, total = totals.get(decision.line, (0, 0))
        totals[decision.line] = (covered + decision.covered, total + decision.total)
    missing = {d.line for d in result.unmeasured if d.reason != "constant_decision"}
    notes = {}
    for number in totals.keys() | missing:
        covered, total = totals.get(number, (0, 0))
        state = "unmeasured" if number in missing else "complete" if covered == total else "incomplete"
        note = text_for(f"rep.html.mcdc_line.{state}", covered=covered, total=total)
        notes[(result.file, number)] = f'<small class="mcdc-note" data-mcdc="{state}">{_e(note)}</small>'
    return notes


def _modified_copy_section(copies: Sequence[ModifiedCopy]) -> list[str]:
    """States that a modified copy was tested, per copy: file, functions, removed keywords (B2)."""
    out = [
        "<h2>Modified copy tested</h2>",
        "<p>A modified copy of a source file was tested, not the delivered file. The functions "
        "below were tested from that copy, with the listed keywords removed so a wrap could replace "
        "them. The results describe the copy.</p>",
    ]
    for copy in copies:
        out.append(
            f"<p>copy: {_e(copy.copy_name, 'copy name')}; original: "
            f"{_e(copy.original_path, 'original path')}</p>"
        )
        out.append("<table><tr><th>function</th><th>keywords removed</th></tr>")
        out.extend(
            f"<tr><td>{_e(name, 'function name')}</td>"
            f"<td>{_e(', '.join(sorted(removed)), 'removed keywords')}</td></tr>"
            for name, removed in copy.functions
        )
        out.append("</table>")
    return out


def _justification_section(justifications: Sequence[tuple[Justification, str]]) -> list[str]:
    """What is justified rather than covered, and by whom (TOOL-COV-140, TOOL-COV-150)."""
    out = ["<h2>Justifications</h2>", f"<p>{_e(text_for('rep.html.justification_legend'))}</p>"]
    out.append(
        "<table><tr><th>id</th><th>construct</th><th>author</th><th>date</th><th>rationale</th><th>state</th></tr>"
    )
    for record, state in justifications:
        what = f"justification {describe(record.id)}"
        construct = f"{record.file}:{record.start_line}"
        if record.end_line != record.start_line:
            construct += f"-{record.end_line}"
        if record.condition is not None:
            construct += f" condition {record.condition} of {record.expression}"
        out.append(
            "<tr>"
            + "".join(
                f"<td>{_e(value, what)}</td>"
                for value in (record.id, construct, record.author, record.date, record.rationale,
                              text_for(f"rep.html.justification.{state}"))
            )
            + "</tr>"
        )
    out.append("</table>")
    return out


def _mcdc_section(result: McdcResult, justified: Collection[tuple[int, str, int | None]] = ()) -> list[str]:
    """The MC/DC detail section (TOOL-REP-050): per-decision conditions (WP-REP-04).

    The form and the mechanism are stated here like on every result that
    carries MC/DC data (TOOL-COV-060). A measured result renders one table
    per recorded decision; an unmeasured result states its reason instead.
    A decision the compiler recorded nothing for is named with its reason —
    surfaced, never silently omitted.
    """
    out = ["<h2>MC/DC</h2>"]
    out.append(f"<p>{_e(text_for('rep.html.mcdc_legend'))}</p>")
    out.append(
        f"<p>form: {_e(result.form)}; mechanism: {_e(result.mechanism)}; "
        f"compiler: {_e(result.compiler_version or 'unknown')}</p>"
    )
    if result.status != "measured":
        reason = result.reason or "the result states no reason"
        out.append(f"<p>MC/DC unmeasured: {_e(reason, 'MC/DC reason')}</p>")
        return out

    (covered, total) = (result.covered, result.total)
    inventory = (
        "decision inventory complete" if result.complete else
        "decision inventory incomplete: some decisions have no record" if result.decisions_known else
        "decision inventory unavailable"
    )
    if not total:
        outcomes = "no outcomes to cover"
    else:
        outcomes = "outcome coverage complete" if covered == total else "outcome coverage incomplete"
    out.append(
        f"<p>MC/DC outcomes — measured outcomes: {covered}/{total} ({_percentage(covered or 0, total)}); "
        f"{inventory}; {outcomes}</p>"
    )
    for decision in result.decisions:
        head = f"decision {describe(decision.expression or 'unknown expression')}"
        written = f"{decision.function}:{decision.line}"
        if decision.expression:
            written += f" — {decision.expression}"
        out.append("<table><tr><th>decision</th><th>condition</th><th>true</th><th>false</th></tr>")
        for status in decision.conditions:
            where = f"condition {status.index} of {head}"
            name = status.expression or f"condition {status.index}"
            # Covered wins: a condition shown both ways is not marked, whatever was recorded for it.
            unshown = not (status.seen_true and status.seen_false) and decision.covered < decision.total
            if unshown and (decision.line, decision.expression, status.index) in justified:
                name += " [justified]"
            out.append(
                f'<tr><td>{_e(written, f"decision {head}")}</td>'
                f'<td>{_e(name, where)}</td>'
                f'<td>{_DIRECTION_WORDS[status.seen_true]}</td>'
                f'<td>{_DIRECTION_WORDS[status.seen_false]}</td></tr>'
            )
        out.append("</table>")
    if result.unmeasured:
        out.append("<h3>Decisions with no record</h3>")
        out.append("<table><tr><th>decision</th><th>reason</th></tr>")
        out.extend(
            f'<tr><td>{_e(f"{skipped.function}:{skipped.line}", "unmeasured decision")}</td>'
            f'<td>{_e(f"{skipped.reason}: {skipped.detail}", "unmeasured decision reason")}</td></tr>'
            for skipped in result.unmeasured
        )
        out.append("</table>")
    return out

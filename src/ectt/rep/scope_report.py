# implements: TOOL-UIX-300, TOOL-REP-070
"""One report of the latest results of an environment, or of one unit of it.

The statuses and coverage are those of the project tree, so a report and the tree cannot disagree:
a result older than its case or its sources is ``not_run``, and a report with any such test, any
note on a unit, or a unit with no test or no measured coverage, says it is partial.
"""

from __future__ import annotations

import datetime
import os
import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace
from pathlib import Path

from ectt.core.determinism import FixedClock
from ectt.core.provenance import build_provenance
from ectt.cov.justification import Justification, annotate_coverage
from ectt.cov.justification_store import load_justifications
from ectt.cov.model import GcovDocument, GcovFile
from ectt.prj.environments import list_environments
from ectt.prj.project import Project
from ectt.rep.coverage_interchange import export_lcov
from ectt.rep.html import render_html
from ectt.rep.machine_formats import render_cobertura, render_junit
from ectt.rep.model import (
    REPORT_MODEL_SCHEMA_VERSION,
    ExecutionFacts,
    coverage_entry,
    make_report_model,
    test_entry,
)
from ectt.rep.pdf import render_pdf
from ectt.rep.render import render_text
from ectt.rep.tree import Node, build_digest, build_tree, judged, load_cases

__all__ = ["REPORT_SUFFIXES", "ScopeReport", "build_scope_report"]

#: Every kind, and how its file name ends.
REPORT_SUFFIXES = {
    "html": ".html",
    "pdf": ".pdf",
    "text": ".txt",
    "junit": ".junit.xml",
    "lcov": ".info",
    "cobertura": ".cobertura.xml",
}

_HEADER_SUFFIXES = (".h", ".hh", ".hpp", ".hxx", ".inc", ".inl")


@dataclass(frozen=True)
class ScopeReport:
    data: bytes
    counts: dict[str, int]
    partial: bool
    notes: list[str]


def _id(name: str) -> str:
    """``name`` as the report model takes an id: without whitespace."""
    return re.sub(r"\s", "%20", name)


def _joined(values: Iterable[str]) -> str:
    return "; ".join(sorted(set(values)))


def _strays(root: Path, tree: Node, units: Sequence[Node]) -> list[str]:
    """A line for each unit that test cases name, no environment has, and that could be one of ``units``.

    A source that is there under no environment is in no scope. A name of no file, or of a header, is a
    typo or a rename, and nobody can tell where its cases belong. A file of ``units`` named another way
    is theirs.
    """
    built = {node.unit for environment in tree.children for node in environment.children}
    found: list[str] = []
    for name, cases in sorted(load_cases(root, []).items()):  # what cannot be read is in the tree's problems
        path = root / name
        if name in built:
            continue
        # os.path.isfile, not Path.is_file: it answers False where the other raises.
        if (
            not os.path.isfile(path)
            or path.suffix.lower() in _HEADER_SUFFIXES
            or any(os.path.isfile(root / n.unit) and path.samefile(root / n.unit) for n in units)
        ):
            found.append(f"{len(cases)} test case(s) for {name} are in no environment")
    return found


def _justifications(project: Project, units: Sequence[Node]) -> list[tuple[Justification, str]]:
    """The records of ``units`` with their state against the runs their coverage was read from."""
    store = load_justifications(project)  # a damaged store is an error
    found: list[tuple[Justification, str]] = []
    for node in units:
        mine = [record for record in store if record.file == node.unit]
        if mine and node.unit_coverage is not None:
            found += judged(mine, build_digest(project, node.unit, node.unit_coverage.documents))
    return found


def build_scope_report(project: Project, environment: str, unit: str, kind: str) -> ScopeReport | None:
    """The report of ``environment`` (of ``unit`` only, unless ""), or None when ``kind`` has nothing to report."""
    tree, problems = build_tree(project)
    scope = next(node for node in tree.children if node.name == environment)
    units = [node for node in scope.children if not unit or node.unit == unit]
    cases: list[tuple[str, Node]] = []
    # What could not be read can have taken cases or coverage with it, so the report is then partial.
    # Of the cases in no environment, only those that could be of this scope say anything about it.
    unread = [problem for problem in problems if not problem.endswith("are in no environment")]
    measured = [node for node in units if node.total]
    # Nothing known about a unit is not the same as nothing wrong with it. JUnit holds no coverage.
    measuring = kind != "junit" and (bool(measured) or any(
        entry.name == environment and entry.environment is not None and entry.environment.coverage != "none"
        for entry in list_environments(project)
    ))
    missing = [f"{node.unit}: no test of it is known" for node in units
               if not any(below.kind == "case" for below in node.walk())]
    missing += [f"{node.unit}: no current coverage of it" for node in units if measuring and not node.total]
    missing += _strays(project.root, tree, units)
    notes = list(unread)
    for holder in units:
        notes += [f"{holder.unit}: {note}" for note in holder.notes]
        for node in holder.walk():
            if node.kind != "case":
                continue
            # The same test name can be in two units; in one report they must stay two tests.
            label = _id(node.test_id if unit else f"{holder.unit}:{node.test_id}")
            cases.append((label, node))
            if node.stale:
                notes += [f"{label}: {note}" for note in node.notes]
    notes += missing  # last: the window shows the first few, and what a run said matters more
    # A file with nothing in it would read as a clean report.
    needs = {"junit": cases, "lcov": measured, "cobertura": measured}.get(kind, cases or measured)
    if not needs:
        return None

    tests = tuple(test_entry(label, node.outcome, node.digest) for label, node in sorted(cases, key=lambda c: c[0]))
    ran = [node for _label, node in cases if node.execution is not None]
    where = [node.execution.where for node in ran if node.execution]
    targets = [node.execution.target_id for node in ran if node.execution and node.execution.target_id]
    facts = ExecutionFacts(
        # Recorded, never guessed: what no run says is written as unknown.
        where=_joined(where) or "unknown",
        toolchain=_joined(node.execution.toolchain for node in ran if node.execution) or "unknown",
        target_id=_joined(targets) or None,
    )
    when = None
    if ran:
        newest = max(node.ran_at for node in ran) / 1e9
        when = FixedClock(datetime.datetime.fromtimestamp(newest, datetime.UTC))
    model = make_report_model(
        run_id=_id(f"report:{environment}:{unit}" if unit else f"report:{environment}"),
        tests=tests,
        coverage=tuple(coverage_entry(_id(node.unit), node.covered, node.total) for node in measured),
        partial=bool(unread or missing)
        or any(t.status == "not_run" for t in tests)
        or any(node.stale or node.notes for node in units),
        generated_at=when.isoformat() if when else "",
        execution=facts,
        provenance=build_provenance(clock=when, schema_versions={"report_model": REPORT_MODEL_SCHEMA_VERSION}),
    )
    marked = [replace(node.case, case_id=label) for label, node in cases if node.case is not None]

    files = tuple(
        GcovFile(
            file=node.unit,
            functions=node.unit_coverage.functions,
            lines=tuple(node.unit_coverage.lines[n] for n in sorted(node.unit_coverage.lines)),
        )
        for node in measured
        if node.unit_coverage is not None
    )
    document = GcovDocument(format_version="1", gcc_version="", data_file=environment, files=files)
    if kind == "pdf":
        data = render_pdf(model, cases=marked)
    elif kind == "html":
        sources = {
            node.unit: project.resolve_path(node.unit).read_text(encoding="utf-8", errors="replace")
            for node in measured
            if project.resolve_path(node.unit).is_file()  # the report lists the others as not available
        }
        records = _justifications(project, measured)
        valid = [record for record, state in records if state == "valid"]
        annotated = annotate_coverage(document, valid, {record.file: record.source_digest for record in valid})
        data = render_html(model, annotated, sources, cases=marked, justifications=records).encode("utf-8")
    else:
        text = {
            "text": lambda: render_text(model, cases=marked),
            "junit": lambda: render_junit(model),
            "lcov": lambda: export_lcov(document),
            "cobertura": lambda: render_cobertura(model),
        }[kind]()
        data = text.encode("utf-8")
    return ScopeReport(data, dict(scope.counts if not unit else units[0].counts), model.partial, notes)

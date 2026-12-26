# implements: TOOL-TRC-020, TOOL-TRC-030, TOOL-TRC-040, TOOL-TRC-110, TOOL-UIX-310
"""``trace-matrix``: requirements, the test cases linked to them and each case's latest results, as JSON.

Links are the ``requirements`` of the cases in ``tests/*.tests``; results are those the project tree
shows, so an outdated one counts as not run. ``--requirements`` names the requirements to report on
(ReqIF, CSV or ``ID: title`` text): only then can a requirement without a test be listed.

A test is one case of one unit. Its status is the worst outcome among the environments that ran it, or
``not_run``. A case id used by more than one unit is written ``<id>@<unit>``, blanks in the unit as ``%20``.
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
from typing import Any, TextIO

from ectt.ana.model import AnalysisModel
from ectt.ana.persist import read_analysis_model
from ectt.atg.lifecycle import UNREVIEWED, expected_status
from ectt.cli.errors import CliError
from ectt.cli.exit_codes import EXIT_SUCCESS
from ectt.core.text import message as text_for
from ectt.prj.project import Project
from ectt.rep.tree import Node, build_tree, load_cases
from ectt.trc.associations import AssociationSet
from ectt.trc.errors import TrcError
from ectt.trc.imports import (
    RequirementRecord,
    import_reqif,
    import_requirements_csv,
    import_requirements_text,
)
from ectt.trc.matrix import TEST_SEVERITY, build_matrix
from ectt.trc.unlinked import find_unlinked

__all__ = ["HANDLERS", "TRACE_MATRIX_COMMAND"]

TRACE_MATRIX_COMMAND = "trace-matrix"

#: (unit, case id): what identifies one test.
_Test = tuple[str, str]


def _requirements(name: str) -> tuple[RequirementRecord, ...]:
    path = Path(name)
    try:
        text = path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError) as exc:
        message = text_for("cli.trace.requirements_unreadable", path=name, problem=str(exc))
        raise CliError(message, reason="unreadable_requirements") from exc
    suffix = path.suffix.lower()
    if suffix == ".csv":
        return import_requirements_csv(text)
    if suffix in (".reqif", ".xml"):
        return import_reqif(text, links=False)  # the cases carry the links
    return import_requirements_text(text)


def _place(
    test: _Test, environment: str, function: str, outcome: str, stale: bool, file: str, line: int
) -> dict[str, Any]:
    return {
        "unit": test[0], "case_id": test[1], "environment": environment, "function": function,
        "function_line": 0, "outcome": outcome, "stale": stale, "notes": [], "file": file, "line": line,
    }


def _places(root: Node) -> dict[_Test, list[dict[str, Any]]]:
    """Every test of the tree, once for each environment that has its unit."""
    found: dict[_Test, list[dict[str, Any]]] = {}
    for environment in root.children:
        for unit in environment.children:
            for holder in unit.children:
                function = holder if holder.kind == "function" else None
                for node in holder.walk():
                    if node.kind != "case":
                        continue
                    test = (node.unit, node.test_id)
                    place = _place(
                        test, node.environment, function.name if function else "", node.outcome, node.stale,
                        node.source_file, node.source_line,
                    )
                    place["function_line"] = function.line if function else 0
                    place["notes"] = list(node.notes)
                    found.setdefault(test, []).append(place)
    return found


def _status(places: list[dict[str, Any]]) -> str:
    """The worst outcome among those that ran; a test that ran nowhere is ``not_run`` (TOOL-TRC-110)."""
    ran = [place["outcome"] for place in places if place["outcome"] != "not_run"]
    return str(max(ran, key=TEST_SEVERITY.__getitem__, default="not_run"))


def _in_id(unit: str) -> str:
    """The unit as part of a test id, which may hold no blank: blanks and ``%`` are percent-encoded."""
    return "".join(
        "".join(f"%{byte:02X}" for byte in char.encode("utf-8")) if char.isspace() or char == "%" else char
        for char in unit
    )


def _matrix(
    project: Project, model: AnalysisModel | None, records: tuple[RequirementRecord, ...] | None
) -> dict[str, Any]:
    unread: list[str] = []
    loaded = load_cases(project.root, unread)
    if unread:
        # A link, and the failing result behind it, would be missed and its requirement could read pass.
        raise CliError(text_for("cli.trace.tests_unreadable", problem="; ".join(unread)), reason="unreadable_test_cases")
    lost: list[str] = []
    tree, problems = build_tree(project, model, lost)
    if lost:
        # A failing result may be among what was not read, and a requirement could read pass.
        raise CliError(text_for("cli.trace.results_unreadable", problem="; ".join(lost)), reason="unreadable_results")
    cases = {
        (unit, case.case_id): (case, path)
        for unit, found in loaded.items()
        for case, path in found
    }
    located = _places(tree)
    tests = sorted(cases.keys() | located.keys())
    shared = Counter(case_id for _unit, case_id in tests)
    names = {(unit, cid): cid if shared[cid] == 1 else f"{cid}@{_in_id(unit)}" for unit, cid in tests}

    associations = AssociationSet()
    for test, (case, path) in sorted(cases.items()):
        for requirement in case.requirements:
            try:
                associations.add(requirement, names[test])
            except TrcError as exc:
                problems.append(f"{path}: {case.case_id}: {requirement!r}: {exc}")

    places: dict[str, list[dict[str, Any]]] = {}
    for test in tests:
        if test in located:
            places[names[test]] = located[test]
        else:  # its unit is in no environment
            case, path = cases[test]
            places[names[test]] = [_place(test, "", case.function, "not_run", case.stale, path, 0)]

    titles = {record.requirement_id: record.title for record in records or ()}
    universe = sorted(titles.keys() | set(associations.requirements()))
    matrix = build_matrix(
        associations,
        {name: _status(at) for name, at in places.items()},
        requirement_universe=universe,
        unreviewed_tests=[names[t] for t, (case, _path) in cases.items() if expected_status(case) == UNREVIEWED],
    )
    gaps = find_unlinked(associations, requirement_universe=universe, test_universe=places)

    answer = matrix.to_dict()
    for row in answer["rows"]:
        requirement = row["requirement_id"]
        row["title"] = titles.get(requirement, "")
        row["in_requirements_file"] = None if records is None else requirement in titles
        for link in row["links"]:
            link["locations"] = places[link["test_id"]]
    answer["unlinked_requirements"] = list(gaps.unlinked_requirements)
    answer["unlinked_tests"] = [{"test_id": name, "locations": places[name]} for name in gaps.unlinked_tests]
    answer["unknown_requirements"] = [] if records is None else [r for r in universe if r not in titles]
    answer["problems"] = problems
    return answer


def run_trace_matrix_command(args: argparse.Namespace, stdout: TextIO) -> int:
    """Print the traceability matrix of the project at ``--root``."""
    records = _requirements(args.requirements) if args.requirements else None
    model = read_analysis_model(args.analysis) if args.analysis else None
    answer = _matrix(Project.open(args.root), model, records)
    answer["requirements_file"] = args.requirements or None
    # ASCII, as coverage-run prints: a redirected output takes the code page on Windows.
    stdout.write(json.dumps(answer, indent=2, sort_keys=True) + "\n")
    return EXIT_SUCCESS


HANDLERS = {TRACE_MATRIX_COMMAND: run_trace_matrix_command}

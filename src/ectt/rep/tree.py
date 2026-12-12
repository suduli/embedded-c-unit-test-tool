# implements: TOOL-UIX-110, TOOL-UIX-120, TOOL-UIX-130, TOOL-UIX-140
"""The project tree: project, environment, unit, function, test case, with aggregated status.

Read only. Everything comes from the layout SDD-003 §2.1 records: ``environments/``, ``scopes/``,
``tests/**/*.tests`` and, below the output root, ``<environment>/results/`` with the result sets
of ``build-run`` and any gcov JSON documents.

Rules, stated once because every number on screen follows from them:

- Outcomes are counted per environment from the newest result of each test. A test with no
  countable result is ``not_run``.
- A result is *stale* when it was produced for an older version of its case, or from a source file
  that has changed since. A stale result is not counted as pass or fail; the node is marked.
- A case whose recorded digest no longer matches its content, and a unit whose source differs from
  the one the analysis model was made from, are marked stale too.
- Coverage is line coverage from the gcov documents, ``covered`` over ``total`` lines. A higher
  node is the sum of its units, never an average. No data is ``None``, which is not 0 %.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ectt.ana.model import AnalysisModel
from ectt.bld.coverage_map import map_unit_path_to_gcov_file
from ectt.core.errors import EcttError
from ectt.cov import read_gcov_document
from ectt.exh.results import ResultRecord
from ectt.prj.environments import Environment, list_environments
from ectt.prj.errors import ProjectError
from ectt.prj.project import Project
from ectt.prj.scopes import read_scope
from ectt.rep.from_archive import result_set_from_dict
from ectt.tcm.datacases import DataDrivenTestCase, load_test_cases_file

__all__ = [
    "INPUTS_NAME",
    "OUTCOMES",
    "RESULTS_NAME",
    "Node",
    "build_tree",
    "filter_tree",
    "find_node",
    "output_root_of",
    "unit_key",
]

OUTCOMES: tuple[str, ...] = ("pass", "fail", "error", "timeout", "not_run")
RESULTS_NAME = "results.json"
INPUTS_NAME = "inputs.json"

_MAX_BYTES = 32 * 1024 * 1024
_MAX_FILES = 20_000


@dataclass
class Node:
    """One row of the tree. ``file`` and ``line`` are what to open for it."""

    id: str
    kind: str  # "project" | "environment" | "unit" | "function" | "case"
    name: str
    environment: str = ""
    unit: str = ""
    test_id: str = ""
    file: str = ""
    line: int = 0
    outcome: str = ""  # of a case
    counts: dict[str, int] = field(default_factory=lambda: dict.fromkeys(OUTCOMES, 0))
    covered: int = 0
    total: int = 0  # 0: no coverage data
    stale: bool = False
    notes: list[str] = field(default_factory=list)
    children: list[Node] = field(default_factory=list)

    def mark_stale(self, why: str) -> None:
        self.stale = True
        if why not in self.notes:
            self.notes.append(why)

    def walk(self) -> Iterator[Node]:
        yield self
        for child in self.children:
            yield from child.walk()

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "kind": self.kind,
            "name": self.name,
            "environment": self.environment,
            "unit": self.unit,
            "test_id": self.test_id,
            "file": self.file,
            "line": self.line,
            "outcome": self.outcome,
            "counts": dict(self.counts),
            "coverage": {"covered": self.covered, "total": self.total} if self.total else None,
            "stale": self.stale,
            "notes": list(self.notes),
            "children": [child.to_dict() for child in self.children],
        }


@dataclass(frozen=True)
class _Run:
    record: ResultRecord
    sources: dict[str, str]  # project-relative path -> sha256 the run was built from
    order: tuple[int, str]


def unit_key(unit: str) -> str:
    """A folder name for one unit: readable, and never the same for two units."""
    readable = "".join(c if c.isalnum() or c in "._-" else "_" for c in unit)[-60:]
    return f"{readable}-{hashlib.sha256(unit.encode('utf-8')).hexdigest()[:8]}"


def output_root_of(project: Project) -> Path:
    return project.resolve_path(project.output_root or "build/ectt")


def _posix(path: str) -> str:
    text = path.replace("\\", "/")
    while text.startswith("./"):
        text = text[2:]
    return text


def _files(directory: Path, pattern: str) -> list[Path]:
    """Matching files really inside ``directory``, in name order."""
    if not directory.is_dir():
        return []
    base = directory.resolve()
    found: list[Path] = []
    for path in directory.rglob(pattern):
        if len(found) >= _MAX_FILES:
            break
        if path.is_file() and not path.is_symlink() and path.resolve().is_relative_to(base):
            found.append(path)
    return sorted(found)


def _read(path: Path) -> bytes:
    with path.open("rb") as handle:
        data = handle.read(_MAX_BYTES + 1)
    if len(data) > _MAX_BYTES:
        raise ValueError(f"larger than {_MAX_BYTES} bytes")
    return data


class _Sources:
    """sha256 of project files, computed once each; ``None`` if missing or outside the project."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self._seen: dict[str, str | None] = {}

    def digest(self, relpath: str) -> str | None:
        if relpath not in self._seen:
            path = self.root / relpath
            value = None
            try:
                if path.resolve().is_relative_to(self.root) and path.is_file():
                    value = hashlib.sha256(path.read_bytes()).hexdigest()
            except OSError:
                value = None
            self._seen[relpath] = value
        return self._seen[relpath]


def _load_cases(root: Path, problems: list[str]) -> dict[str, list[tuple[DataDrivenTestCase, str]]]:
    """Cases by unit path, each with the file it lives in."""
    by_unit: dict[str, list[tuple[DataDrivenTestCase, str]]] = {}
    seen: set[str] = set()
    for path in _files(root / "tests", "*.tests"):
        relpath = path.relative_to(root).as_posix()
        try:
            if path.stat().st_size > _MAX_BYTES:
                raise ValueError("file too large")
            cases = load_test_cases_file(path).cases
        except (EcttError, OSError, ValueError) as exc:
            problems.append(f"{relpath}: {exc}")
            continue
        for case in cases:
            if case.case_id in seen:
                problems.append(f"{relpath}: test case {case.case_id} is defined more than once")
                continue
            seen.add(case.case_id)
            by_unit.setdefault(_posix(case.unit), []).append((case, relpath))
    return by_unit


def _load_results(
    directory: Path, problems: list[str]
) -> tuple[dict[tuple[str, str], _Run], dict[str, list[str]]]:
    """The newest run of each test, keyed by (unit, test id); unit is "" when not recorded.

    The second value lists, per unit, the tests of its latest complete run.
    """
    runs: dict[tuple[str, str], _Run] = {}
    complete: dict[str, tuple[tuple[int, str], list[str]]] = {}
    for path in _files(directory, RESULTS_NAME):
        label = path.relative_to(directory).as_posix()
        try:
            result_set = result_set_from_dict(json.loads(_read(path)))
            order = (path.stat().st_mtime_ns, label)
            unit, sources, selected = "", {}, False
            inputs = path.with_name(INPUTS_NAME)
            if inputs.is_file():
                recorded = json.loads(_read(inputs))
                unit = _posix(str(recorded["unit"]))
                sources = {_posix(str(k)): str(v) for k, v in recorded["sources"].items()}
                selected = bool(recorded.get("selected"))
        except (EcttError, OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
            problems.append(f"results {label}: {exc}")
            continue
        for record in result_set.results:
            key = (unit, record.test_id)
            if key not in runs or runs[key].order < order:
                runs[key] = _Run(record, sources, order)
        if not selected and (unit not in complete or complete[unit][0] < order):
            complete[unit] = (order, [r.test_id for r in result_set.results])
    return runs, {unit: tests for unit, (_order, tests) in complete.items()}


def _load_coverage(
    directory: Path, project: Project, units: list[str], problems: list[str]
) -> dict[str, dict[int, tuple[str, bool]]]:
    """Per unit: line number to (function name, covered), merged over every gcov document."""
    lines: dict[str, dict[int, tuple[str, bool]]] = {}
    paths = _files(directory, "*.gcov.json") + _files(directory, "*.gcov.json.gz")
    for path in paths:
        label = path.relative_to(directory).as_posix()
        try:
            document = read_gcov_document(_read(path))
        except (EcttError, OSError, ValueError) as exc:
            problems.append(f"coverage {label}: {exc}")
            continue
        for unit in units:
            try:
                name = map_unit_path_to_gcov_file(unit, document, root=str(project.root))
            except EcttError:
                continue  # this document does not record the unit
            seen = lines.setdefault(unit, {})
            for gcov_file in document.files:
                if gcov_file.file != name:
                    continue
                for line in gcov_file.lines:
                    function, covered = seen.get(line.line_number, ("", False))
                    seen[line.line_number] = (line.function_name or function, covered or line.count > 0)
    return lines


def _environment_units(project: Project, env: Environment, problems: list[str]) -> list[str]:
    units = [_posix(source) for source in env.sources]
    if env.scope:
        try:
            units += [_posix(member) for member in read_scope(project, env.scope).members]
        except (ProjectError, UnicodeDecodeError) as exc:
            problems.append(f"environment {env.name}: scope {env.scope}: {exc}")
    return sorted(set(units))


def _case_node(
    parent: Node,
    test_id: str,
    run: _Run | None,
    case: DataDrivenTestCase | None,
    cases_file: str,
    sources: _Sources,
) -> Node:
    node = Node(
        id=f"{parent.id}/case:{test_id}",
        kind="case",
        name=test_id,
        environment=parent.environment,
        unit=parent.unit,
        test_id=test_id,
        file=cases_file or parent.unit,
    )
    outcome = run.record.outcome if run is not None else "not_run"
    if case is not None and case.stale:
        node.mark_stale("the case was edited since its digest was recorded")
    if run is not None:
        if case is not None and run.record.test_digest != case.content_digest:
            node.mark_stale(f"the result ({outcome}) is for an older version of the case")
            outcome = "not_run"
        changed = sorted(p for p, digest in run.sources.items() if sources.digest(p) != digest)
        if changed:
            node.mark_stale(f"the result ({run.record.outcome}) is from before {', '.join(changed)} changed")
            outcome = "not_run"
        for failure in run.record.failures:
            node.notes.append(
                f"{failure.assertion}: expected {failure.expected}, got {failure.actual} "
                f"({failure.location.file}:{failure.location.line})"
            )
    node.outcome = outcome
    node.counts[outcome] = 1
    return node


def _aggregate(node: Node) -> None:
    """Counts and staleness from the children; coverage too, above the unit level."""
    for child in node.children:
        for outcome in OUTCOMES:
            node.counts[outcome] += child.counts[outcome]
        node.stale = node.stale or child.stale
        if node.kind in ("project", "environment"):
            node.covered += child.covered
            node.total += child.total


def build_tree(project: Project, model: AnalysisModel | None = None) -> tuple[Node, list[str]]:
    """The whole tree of ``project`` and what could not be read."""
    problems: list[str] = []
    root = Node(id="project", kind="project", name=project.name, file="ectt.project")
    sources = _Sources(project.root)
    cases = _load_cases(project.root, problems)
    analysed: dict[str, Any] = {}
    digests: dict[str, str] = {}
    if model is not None:
        analysed = {_posix(u.path): u for u in model.units}
        digests = {_posix(i.path): i.digest for i in model.provenance.inputs}
    output = output_root_of(project)
    used_units: set[str] = set()

    for entry in list_environments(project):
        env_node = Node(
            id=f"env:{entry.name}",
            kind="environment",
            name=entry.name,
            environment=entry.name,
            file=f"environments/{entry.name}.env",
        )
        root.children.append(env_node)
        if entry.environment is None:
            env_node.notes.append(f"not usable: {entry.problem}")
            continue
        results_dir = output / entry.name / "results"
        units = _environment_units(project, entry.environment, problems)
        used_units.update(units)
        runs, complete = _load_results(results_dir, problems)
        coverage = _load_coverage(results_dir, project, units, problems)
        for unit in units:
            unit_node = Node(
                id=f"{env_node.id}/unit:{unit}",
                kind="unit",
                name=unit,
                environment=entry.name,
                unit=unit,
                file=unit,
            )
            env_node.children.append(unit_node)
            if sources.digest(unit) is None:
                unit_node.mark_stale("the source file is missing")
            elif unit in digests and sources.digest(unit) != digests[unit]:
                unit_node.mark_stale("the source changed since it was analysed")

            functions: dict[str, Node] = {}

            def function_node(name: str, line: int = 0, *, parent: Node, known: dict[str, Node]) -> Node:
                if name not in known:
                    known[name] = Node(
                        id=f"{parent.id}/fn:{name}",
                        kind="function",
                        name=name,
                        environment=parent.environment,
                        unit=parent.unit,
                        file=parent.unit,
                        line=line,
                    )
                return known[name]

            if unit in analysed:
                for function in analysed[unit].functions:
                    function_node(function.name, function.location.line, parent=unit_node, known=functions)

            own_cases = {case.case_id: (case, path) for case, path in cases.get(unit, [])}
            for case_id, (case, path) in sorted(own_cases.items()):
                holder = function_node(case.function, parent=unit_node, known=functions)
                run = runs.get((unit, case_id)) or runs.get(("", case_id))
                holder.children.append(_case_node(holder, case_id, run, case, path, sources))

            # Hand-written tests have no case file: list what the unit's latest full run ran.
            hand_written = [
                _case_node(unit_node, test_id, runs.get((unit, test_id)), None, "", sources)
                for test_id in sorted(complete.get(unit, []))
                if test_id not in own_cases
            ]

            unit_lines = coverage.get(unit, {})
            for function_name, covered in unit_lines.values():
                if function_name:
                    holder = function_node(function_name, parent=unit_node, known=functions)
                    holder.total += 1
                    holder.covered += int(covered)
            unit_node.total = len(unit_lines)
            unit_node.covered = sum(int(covered) for _name, covered in unit_lines.values())

            for name in sorted(functions):
                _aggregate(functions[name])
                unit_node.children.append(functions[name])
            unit_node.children.extend(hand_written)
            _aggregate(unit_node)
        _aggregate(env_node)
    _aggregate(root)

    problems.extend(
        f"{len(cases[unit])} test case(s) for {unit} are in no environment"
        for unit in sorted(set(cases) - used_units)
    )
    return root, problems


def find_node(root: Node, node_id: str) -> Node | None:
    return next((node for node in root.walk() if node.id == node_id), None)


def filter_tree(
    node: Node, *, match: str = "", status: str = "", coverage_below: float | None = None
) -> Node | None:
    """``node`` pruned to what matches every given condition, with the ancestors of each match.

    ``status`` is an outcome (some test of the node has it), ``stale``, or ``untested``.
    ``coverage_below`` keeps measured coverage strictly below that percentage; a node without
    data never matches it. A node that matches with no matching descendant keeps all of them.
    """
    if not (match or status or coverage_below is not None):
        return node

    def matches(n: Node) -> bool:
        if match and match.casefold() not in n.name.casefold():
            return False
        if status == "stale":
            if not n.stale:
                return False
        elif status == "untested":
            if any(n.counts.values()):
                return False
        elif status and not n.counts.get(status):
            return False
        if coverage_below is not None:
            return bool(n.total) and n.covered * 100 < coverage_below * n.total
        return True

    kept = [
        found
        for child in node.children
        if (found := filter_tree(child, match=match, status=status, coverage_below=coverage_below)) is not None
    ]
    if not kept and not matches(node):
        return None
    pruned = Node(**{name: getattr(node, name) for name in node.__dataclass_fields__ if name != "children"})
    pruned.children = kept or node.children
    return pruned

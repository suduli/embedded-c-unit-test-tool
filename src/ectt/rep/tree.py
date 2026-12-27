# implements: TOOL-UIX-110, TOOL-UIX-120, TOOL-UIX-130, TOOL-UIX-140
"""The project tree: project, environment, unit, function, test case, with aggregated status.

Read only. Everything comes from the layout SDD-003 §2.1 records: ``environments/``, ``scopes/``,
``tests/**/*.tests`` and, below the output root, ``<environment>/results/`` with the result sets
of ``build-run`` and any gcov JSON documents.

Rules, stated once because every number on screen follows from them:

- Outcomes are counted per environment. For each unit the newest run of all its tests is the
  baseline, and newer runs of selected tests lie over it. A baseline or overlay that did not build
  gives ``not_run``; one that did not finish keeps only the tests it had finished. Nothing older
  shows through. A test with no countable result is ``not_run``.
- A result is *stale* when it was produced for an older version of its case or, hand-written, of
  its harness, or from a source, header or stub file that has changed since. A stale result is not
  counted as pass or fail; the node is marked.
- A case whose recorded digest no longer matches its content, and a unit whose source differs from
  the one the analysis model was made from, are marked stale too.
- The legacy ``coverage`` field is line execution coverage; ``coverage_metrics`` adds branch
  and function coverage using the backend metric definitions. A higher
  node is the sum of its units, never an average. No data is ``None``, which is not 0 %. A
  document older than the unit's sources is left out and the unit is marked stale.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import stat
from collections.abc import Callable, Collection, Iterable, Iterator
from dataclasses import dataclass, field, replace
from fnmatch import fnmatch
from pathlib import Path
from typing import Any

from ectt.ana.model import AnalysisModel
from ectt.bld.coverage_map import map_unit_path_to_gcov_file
from ectt.bld.hostcoverage import PUBLISHED
from ectt.core.determinism import canonical_json
from ectt.core.errors import EcttError
from ectt.core.text import message as text_for
from ectt.cov import read_gcov_document
from ectt.cov.justification import AnnotatedLine, Justification, annotate_coverage
from ectt.cov.justification_store import load_justifications, source_digest
from ectt.cov.merge import _merge_files
from ectt.cov.metrics import branch_coverage, function_coverage
from ectt.cov.model import GcovDocument, GcovFile, GcovFunction, GcovLine
from ectt.exh.results import ExecutionMetadata, ResultRecord
from ectt.prj.environments import Environment, list_environments
from ectt.prj.errors import ProjectError
from ectt.prj.project import Project
from ectt.prj.scopes import read_scope
from ectt.rep.from_archive import result_set_from_dict
from ectt.tcm.datacases import DataDrivenTestCase, load_test_cases_file

__all__ = [
    "CHANGED_SINCE_RUN",
    "INPUTS_NAME",
    "INPUTS_VERSION",
    "PROGRESS_VERSION",
    "OUTCOMES",
    "RESULTS_NAME",
    "JOURNAL_NAME",
    "Node",
    "build_digest",
    "build_tree",
    "filter_tree",
    "find_node",
    "judged",
    "load_cases",
    "output_root_of",
    "unit_coverage",
    "unit_key",
]

OUTCOMES: tuple[str, ...] = ("pass", "fail", "error", "timeout", "not_run")
RESULTS_NAME = "results.json"
#: One result set per line, one line per finished test; only an unfinished run leaves it.
JOURNAL_NAME = "results.partial.jsonl"
INPUTS_NAME = "inputs.json"
#: ``inputs.json``, written by ``build-run`` beside the results it describes (SDD-003 §5).
INPUTS_VERSION = "1"
#: ``build_digest`` of a run whose files have changed since it compiled them: no justification matches it.
CHANGED_SINCE_RUN = "0" * 64
#: Of the ``ectt_progress`` lines ``build-run --progress`` writes.
PROGRESS_VERSION = 1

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
    #: Of a failed case: assertion, expected, actual, what the harness reported, and the
    #: ``file``/``line`` to open ("" and 0 when no such file is found).
    failures: list[dict[str, Any]] = field(default_factory=list)
    #: Of a test: the file and line that define it (its ``.tests`` entry, or the harness).
    source_file: str = ""
    source_line: int = 0
    children: list[Node] = field(default_factory=list)
    branch_covered: int = 0
    branch_total: int = 0
    function_covered: int = 0
    function_total: int = 0
    #: What a report needs and the tree does not show (not part of :meth:`to_dict`): of a test that
    #: ran, the digest of the definition it ran, where it ran and when (file time, ns); of a case,
    #: its definition; of a unit, its measured lines.
    digest: str = ""
    execution: ExecutionMetadata | None = None
    ran_at: int = 0
    case: DataDrivenTestCase | None = None
    unit_coverage: UnitCoverage | None = None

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
            "coverage_metrics": {
                "branches": {"covered": self.branch_covered, "total": self.branch_total} if self.branch_total else None,
                "functions": {"covered": self.function_covered, "total": self.function_total} if self.function_total else None,
            },
            "stale": self.stale,
            "notes": list(self.notes),
            "failures": [dict(failure) for failure in self.failures],
            "source_file": self.source_file,
            "source_line": self.source_line,
            "children": [child.to_dict() for child in self.children],
        }


@dataclass(frozen=True)
class _Run:
    """One result of one test, and what the run that produced it was made from."""

    record: ResultRecord
    sources: dict[str, str]  # project-relative path -> sha256
    harness: str  # project-relative path of harness.c
    execution: ExecutionMetadata | None
    ran_at: int


@dataclass(frozen=True)
class _Attempt:
    """One ``build-run`` of one unit, read back from its folder."""

    order: tuple[int, str]
    status: str  # "done" | "build_failed" | "incomplete"
    selected: tuple[str, ...] | None  # None: every test of the unit
    sources: dict[str, str]
    harness: str
    cases: tuple[str, ...]
    tests: tuple[str, ...] | None  # hand-written; None: the harness was never read
    records: tuple[ResultRecord, ...]
    execution: ExecutionMetadata | None
    lost: str = ""  # why results this run recorded cannot be read
    argument_files: frozenset[str] = frozenset()  # those of ``sources`` that only gave compiler arguments


@dataclass
class _Current:
    """What the runs of one unit say now."""

    runs: dict[str, _Run] = field(default_factory=dict)
    hand_written: tuple[str, ...] = ()
    cases: frozenset[str] = frozenset()  # ids that were generated cases when they ran
    sources: frozenset[str] = frozenset()
    note: str = ""
    superseded: frozenset[str] = frozenset()  # folders of runs a newer full run replaced
    lost: tuple[str, ...] = ()  # of the runs that count: results that cannot be read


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


def _is_link(entry: os.DirEntry[str]) -> bool:
    """A symbolic link or a junction, told from what listing its folder already gave."""
    if entry.is_symlink():
        return True
    if os.name != "nt":
        return False
    attributes = getattr(entry.stat(follow_symlinks=False), "st_file_attributes", 0)
    return bool(attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def _is_folder(entry: os.DirEntry[str]) -> bool:
    try:
        return entry.is_dir()
    except OSError:  # a loop of links
        return False


def _walk(top: str, failed: Callable[[OSError], None]) -> Iterator[tuple[list[os.DirEntry[str]], list[os.DirEntry[str]]]]:
    """The folders and the other entries of each folder from ``top`` down.

    As ``os.walk``, symbolic folders are not entered; nor is a junction leading back to a folder it is in.
    """
    real = os.path.realpath(top)
    pending = [(top, real, frozenset({real}))]
    while pending:
        folder, real, above = pending.pop()
        try:
            with os.scandir(folder) as listed:
                entries = list(listed)
        except OSError as error:
            failed(error)
            continue
        folders = [e for e in entries if _is_folder(e)]
        yield folders, [e for e in entries if e not in folders]
        for entry in folders:  # without those the caller dropped
            if entry.is_symlink():
                continue
            inner = os.path.realpath(entry.path) if _is_link(entry) else os.path.join(real, entry.name)
            if inner not in above:
                pending.append((entry.path, inner, above | {inner}))


def _not_a_folder(directory: Path) -> Path | None:
    """What stands where ``directory`` or a parent of it should be, such as a link to nothing."""
    for part in (directory, *directory.parents):
        if part.is_dir():
            break
        if os.path.lexists(part):
            return part
    return None


def _files(directory: Path, pattern: str, left_out: list[str] | None = None) -> list[Path]:
    """Matching files really inside ``directory``, in name order.

    ``left_out`` gets what could hold a match and was not read.
    """
    missed = [] if left_out is None else left_out
    if not directory.is_dir():
        if (part := _not_a_folder(directory)) is not None:
            missed.append(f"{part}: not a folder that can be read")
        return []
    base = os.path.realpath(directory)
    found: list[Path] = []

    def unlistable(error: OSError) -> None:
        missed.append(f"{error.filename}: {error.strerror}")

    def inside(path: str) -> bool:
        return Path(os.path.realpath(path)).is_relative_to(base)

    for folders, others in _walk(os.fspath(directory), unlistable):
        for entry in list(folders):
            if not _is_link(entry) or inside(entry.path):
                continue
            folders.remove(entry)  # a link that leads out is not followed
            if any(fnmatch(f.name, pattern) for _, files in _walk(entry.path, unlistable) for f in files):
                missed.append(f"{entry.path}: a link that leads elsewhere, not read")
        for entry in others:
            leads_out = _is_link(entry) and not inside(entry.path)
            if leads_out and not os.path.exists(entry.path):
                missed.append(f"{entry.path}: a link to nothing")
            elif not fnmatch(entry.name, pattern):
                continue
            elif leads_out:
                missed.append(f"{entry.path}: a link that leads elsewhere, not read")
            elif entry.is_file() and not entry.is_symlink():
                if len(found) >= _MAX_FILES:
                    missed.append(f"{directory}: more than {_MAX_FILES} files named {pattern}, the rest not read")
                    return sorted(found)
                found.append(Path(entry.path))
    return sorted(found)


def _recorded_name(root: Path, unit: str) -> str:
    """The name ``build-run`` records for ``unit``: that of the file as it is on disk."""
    real = (root / unit).resolve()
    return real.relative_to(root).as_posix() if real.is_relative_to(root) else real.as_posix()


def _read(path: Path) -> bytes:
    with path.open("rb") as handle:
        data = handle.read(_MAX_BYTES + 1)
    if len(data) > _MAX_BYTES:
        raise ValueError(f"larger than {_MAX_BYTES} bytes")
    return data


class _Sources:
    """sha256 of the files runs were built from, computed once each; ``None`` if unreadable.

    A relative path must stay inside the project. An absolute one is a file ``build-run`` was
    pointed at outside it; it is only hashed, never shown.
    """

    def __init__(self, root: Path) -> None:
        self.root = root
        self._seen: dict[str, str | None] = {}
        self._cases: dict[str, dict[str, int]] = {}
        self._beside: dict[str, list[str]] = {}
        self._tests: dict[str, dict[str, int]] = {}
        #: Where a reported name was found, by (name, harness, sources): thousands of failures share few.
        self.located: dict[tuple[str, str, tuple[str, ...]], str] = {}

    def definition_line(self, harness: str, test: str) -> int:
        """The line of a hand-written test in ``harness``, which is read once."""
        if harness not in self._tests:
            self._tests[harness] = _definition_lines(self.root / harness)
        return self._tests[harness].get(test, 0)

    def case_line(self, cases_file: str, case_id: str) -> int:
        """The line of the case in its file, which is read once."""
        if cases_file not in self._cases:
            self._cases[cases_file] = _case_lines(self.root / cases_file)
        return self._cases[cases_file].get(case_id, 0)

    def beside(self, harness: str) -> list[str]:
        """The files in the harness folder, listed once."""
        if harness not in self._beside:
            folder = (self.root / harness).parent
            found: list[str] = []
            try:
                for path in sorted(folder.iterdir())[:_MAX_FILES]:
                    if path.is_file():
                        real = path.resolve()
                        found.append(
                            (real.relative_to(self.root) if real.is_relative_to(self.root) else real).as_posix()
                        )
            except OSError:
                pass
            self._beside[harness] = found
        return self._beside[harness]

    def digest(self, relpath: str) -> str | None:
        if relpath not in self._seen:
            path = self.root / relpath
            value = None
            try:
                inside = Path(relpath).is_absolute() or path.resolve().is_relative_to(self.root)
                if inside and path.is_file():
                    value = hashlib.sha256(path.read_bytes()).hexdigest()
            except OSError:
                value = None
            self._seen[relpath] = value
        return self._seen[relpath]


def load_cases(root: Path, problems: list[str]) -> dict[str, list[tuple[DataDrivenTestCase, str]]]:
    """Cases by unit path, each with the file it lives in."""
    by_unit: dict[str, list[tuple[DataDrivenTestCase, str]]] = {}
    seen: set[tuple[str, str]] = set()
    for path in _files(root / "tests", "*.tests", problems):
        relpath = path.relative_to(root).as_posix()
        try:
            if path.stat().st_size > _MAX_BYTES:
                raise ValueError("file too large")
            cases = load_test_cases_file(path).cases
        except (EcttError, OSError, ValueError) as exc:
            problems.append(f"{relpath}: {exc}")
            continue
        for case in cases:
            unit = _posix(case.unit)
            if (unit, case.case_id) in seen:
                problems.append(f"{relpath}: test case {case.case_id} of {unit} is defined more than once")
                continue
            seen.add((unit, case.case_id))
            by_unit.setdefault(unit, []).append((case, relpath))
    return by_unit


def _attempt(path: Path, label: str, problems: list[str]) -> tuple[str, _Attempt]:
    """The unit and the run that ``inputs.json`` at ``path`` describes."""
    data = json.loads(_read(path))
    if data["schema_version"] != INPUTS_VERSION:
        raise ValueError(f"{INPUTS_NAME} has unsupported schema_version {data['schema_version']!r}")
    status = str(data["status"])
    if status not in ("done", "build_failed", "incomplete"):
        raise ValueError(f"unknown run status {status!r}")
    records: tuple[ResultRecord, ...] = ()
    execution: ExecutionMetadata | None = None
    lost = ""
    if status == "done":
        try:
            result_set = result_set_from_dict(json.loads(_read(path.with_name(RESULTS_NAME))))
            records, execution = result_set.results, result_set.execution
        except (EcttError, OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
            # The run happened and its results are lost: it still supersedes older ones.
            lost = f"results {label}: {exc}"
            problems.append(lost)
            status = "incomplete"
    elif status == "incomplete" and path.with_name(JOURNAL_NAME).is_file():
        try:
            # The text after the last newline is a line the run was stopped while writing.
            lines = _read(path.with_name(JOURNAL_NAME)).split(b"\n")[:-1]
            sets = [result_set_from_dict(json.loads(line)) for line in lines]
            records = tuple(r for one in sets for r in one.results)
            execution = sets[0].execution if sets else None
        except (EcttError, OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
            lost = f"results {label}: {exc}"
            problems.append(lost)
    selected, tests = data["selected"], data["tests"]
    return _posix(str(data["unit"])), _Attempt(
        order=(path.stat().st_mtime_ns, label),
        status=status,
        selected=None if selected is None else tuple(str(i) for i in selected),
        sources={_posix(str(k)): str(v) for k, v in data["sources"].items()},
        harness=_posix(str(data["harness"])),
        cases=tuple(str(i) for i in data["cases"]),
        tests=None if tests is None else tuple(str(i) for i in tests),
        records=records,
        execution=execution,
        lost=lost,
        argument_files=frozenset(_posix(str(name)) for name in data.get("argument_files", ())),
    )


def _current(attempts: list[_Attempt]) -> _Current:
    """The newest full run, overlaid with the newer runs of selected tests."""
    attempts = sorted(attempts, key=lambda a: a.order)
    full = [a for a in attempts if a.selected is None]
    baseline = full[-1] if full else None
    overlays = [a for a in attempts if a.selected is not None and (baseline is None or a.order > baseline.order)]
    layers = ([baseline] if baseline is not None else []) + overlays
    out = _Current(
        cases=frozenset(i for a in layers for i in a.cases),
        # What coverage is timed against; a run's argument files are compared by content instead.
        sources=frozenset(p for a in layers for p in a.sources if p not in a.argument_files),
    )
    # The last full run that got far enough to know which tests the harness has.
    hand = next((a.tests for a in reversed(full) if a.tests is not None), ())
    names = dict.fromkeys(hand)
    for attempt in layers:
        if attempt.selected is not None:
            names.update(dict.fromkeys(i for i in attempt.selected if i in (attempt.tests or ())))
            for test_id in attempt.selected:
                out.runs.pop(test_id, None)
        for record in attempt.records:
            out.runs[record.test_id] = _Run(
                record, attempt.sources, attempt.harness, attempt.execution, attempt.order[0]
            )
    out.hand_written = tuple(sorted(names))
    out.superseded = frozenset(a.order[1] for a in attempts) - frozenset(a.order[1] for a in layers)
    out.lost = tuple(a.lost for a in layers if a.lost)
    last = layers[-1] if layers else None
    if last is not None and last.status != "done":
        out.note = "the last build failed" if last.status == "build_failed" else "the last run did not finish"
    elif baseline is not None and baseline.status != "done":
        out.note = "the last full run did not build or finish"
    return out


def _load_results(directory: Path, problems: list[str], unread: list[str] | None = None) -> dict[str, _Current]:
    """What the runs below ``directory`` say, per unit; ``unread`` gets the folders nothing is known of."""
    attempts: dict[str, list[_Attempt]] = {}
    left_out: list[str] = []
    for path in _files(directory, INPUTS_NAME, left_out):
        label = path.parent.relative_to(directory).as_posix()
        try:
            unit, attempt = _attempt(path, label, problems)
        except (EcttError, OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
            problems.append(f"results {label}: {exc}")
            if unread is not None:  # not even its unit is known
                unread.append(problems[-1])
            continue
        attempts.setdefault(unit, []).append(attempt)
    for name in (RESULTS_NAME, JOURNAL_NAME):
        for path in _files(directory, name, left_out):
            if path.with_name(INPUTS_NAME).is_file():
                continue
            label = path.relative_to(directory).as_posix()
            why = f"results {label}: ignored, there is no {INPUTS_NAME} saying what it was built from"
            if name == RESULTS_NAME:
                problems.append(why)
            if unread is not None:
                unread.append(why)
    missed = list(dict.fromkeys(left_out))  # the same link is met once for each name
    problems.extend(f"results {why}" for why in missed)
    if unread is not None:
        unread.extend(missed)
    return {unit: _current(found) for unit, found in attempts.items()}


def _newest_change(root: Path, paths: list[str]) -> int:
    """The latest modification time among ``paths``; a missing file counts as never."""
    newest = 0
    for relpath in paths:
        try:
            newest = max(newest, (root / relpath).stat().st_mtime_ns)
        except OSError:
            continue
    return newest


@dataclass(frozen=True)
class UnitCoverage:
    """One unit's coverage as the tree and the annotation both read it."""

    file: str  # the gcov file name the lines were read from; "" when no document records the unit
    lines: dict[int, GcovLine]  # merged over the current documents, by line number
    outdated: bool  # a document was measured before a source changed and is left out
    functions: tuple[GcovFunction, ...] = ()
    #: The gcov documents that record the unit: the current ones, or the outdated ones when there is no other.
    documents: tuple[Path, ...] = ()


def _merge_counts(existing: GcovFile, incoming: GcovFile) -> GcovFile:
    """Line and function counts only, for two records that cannot be merged in full."""
    lines = {line.line_number: line for line in existing.lines}
    for line in incoming.lines:
        have = lines.get(line.line_number)
        lines[line.line_number] = line if have is None else replace(
            have, count=have.count + line.count, unexecuted_block=have.unexecuted_block or line.unexecuted_block
        )
    functions = {fn.name: fn for fn in existing.functions}
    for fn in incoming.functions:
        old = functions.get(fn.name)
        functions[fn.name] = fn if old is None else replace(old, execution_count=old.execution_count + fn.execution_count)
    return GcovFile(
        file=existing.file,
        functions=tuple(functions[name] for name in sorted(functions)),
        lines=tuple(lines[number] for number in sorted(lines)),
    )


def _arguments_changed(document: Path, hashes: _Sources) -> bool:
    """Whether a file the run of ``document`` only took compiler arguments from reads differently now.

    Such a file is judged by content and not by time: each run can be given its own, and builds write
    them again. Nothing is known of a document copied in by hand or of a record that cannot be read, and a
    file that is gone counts as a missing source does.
    """
    if document.name != PUBLISHED:
        return False
    try:
        record = json.loads(_read(document.with_name(INPUTS_NAME)))
        return any(
            hashes.digest(name) not in (None, record["sources"][name]) for name in record.get("argument_files", ())
        )
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return False


def _load_unit_coverage(
    directory: Path,
    project: Project,
    units: dict[str, list[str]],
    problems: list[str],
    superseded: frozenset[str] = frozenset(),
    hashes: _Sources | None = None,
) -> dict[str, UnitCoverage]:
    """Each unit's coverage, merged over the gcov documents of one environment.

    ``units`` maps each unit to its source files. A document older than one of them was measured
    from other code, as was one whose run took arguments from a file that now reads differently: it is
    left out and the unit is marked outdated. This is the one loader for the tree's coverage counts and
    for the per-line annotation, so they cannot disagree.
    """
    hashes = hashes or _Sources(project.root)
    merged: dict[str, GcovFile] = {}
    files: dict[str, str] = {}
    outdated: set[str] = set()
    mixed: set[str] = set()  # units whose documents were instrumented differently
    current: dict[str, list[Path]] = {}
    older: dict[str, list[Path]] = {}
    changed = {unit: _newest_change(project.root, sources) for unit, sources in units.items()}
    paths = _files(directory, "*.gcov.json") + _files(directory, "*.gcov.json.gz")
    for path in paths:
        label = path.relative_to(directory).as_posix()
        # What build-run collected belongs to its run: a replaced run no longer counts.
        # A document copied in by hand has no run, and always counts.
        if path.name == PUBLISHED and path.parent.relative_to(directory).as_posix() in superseded:
            continue
        try:
            document = read_gcov_document(_read(path))
            measured = path.stat().st_mtime_ns
        except (EcttError, OSError, ValueError) as exc:
            problems.append(f"coverage {label}: {exc}")
            continue
        for unit in units:
            try:
                name = map_unit_path_to_gcov_file(unit, document, root=str(project.root))
            except EcttError:
                continue  # this document does not record the unit
            if measured < changed[unit] or _arguments_changed(path, hashes):
                outdated.add(unit)
                older.setdefault(unit, []).append(path)
                continue
            current.setdefault(unit, []).append(path)
            files.setdefault(unit, name)  # the first name reported; each document's own lines still count
            for gcov_file in document.files:
                if gcov_file.file != name:
                    continue
                try:
                    combined = _merge_files(merged[unit], gcov_file, unit) if unit in merged else gcov_file
                except EcttError as exc:
                    problems.append(f"coverage {label}: {exc}")
                    mixed.add(unit)
                    combined = _merge_counts(merged[unit], gcov_file)
                try:
                    # Tree attribution historically follows the last named record; counters and
                    # instrumentation compatibility still follow the coverage backend's merger.
                    incoming_names = {line.line_number: line.function_name for line in gcov_file.lines}
                    merged[unit] = replace(combined, lines=tuple(
                        replace(line, function_name=incoming_names.get(line.line_number) or line.function_name)
                        for line in combined.lines
                    ))
                except EcttError as exc:
                    problems.append(f"coverage {label}: {exc}")
    # Branch and condition figures of differently instrumented documents cannot be combined.
    for unit in mixed:
        merged[unit] = replace(merged[unit], lines=tuple(
            replace(line, branches=(), conditions=(), calls=()) for line in merged[unit].lines
        ))
    return {
        unit: UnitCoverage(
            files.get(unit, ""),
            {line.line_number: line for line in merged.get(unit, GcovFile(file=unit)).lines},
            unit in outdated,
            merged.get(unit, GcovFile(file=unit)).functions,
            tuple(current.get(unit) or older.get(unit, ())),
        ) for unit in units
    }


def _tree_lines(coverage: UnitCoverage) -> dict[int, tuple[tuple[str, ...], bool]]:
    """Per line: (function names, covered), as the tree's counts read them."""
    return {
        number: ((line.function_name or "", *line.shared_functions), line.count > 0)
        for number, line in coverage.lines.items()
    }


def _environment_units(project: Project, env: Environment, problems: list[str]) -> list[str]:
    units = [_posix(source) for source in env.sources]
    if env.scope:
        try:
            units += [_posix(member) for member in read_scope(project, env.scope).members]
        except (ProjectError, UnicodeDecodeError) as exc:
            problems.append(f"environment {env.name}: scope {env.scope}: {exc}")
    return sorted(set(units))


#: What generated checks report as their source file.
_GENERATED = "ectt-generated"


def _as_reported(path: str) -> str:
    """``path`` as the harness prints it: blanks and control characters become ``_``."""
    return "".join("_" if c <= " " or c == "\x7f" else c for c in path.replace("\\", "/")).casefold()


#: An ``id`` entry, on its own line or inside a flow mapping.
_ID_ENTRY = re.compile(r"""(?:^\s*(?:-\s*)?|[{,]\s*)["']?id["']?\s*:\s*["']?([^"',}\]#\s]+)["']?\s*(?=$|[,}#])""")


def _case_lines(path: Path) -> dict[str, int]:
    """Case id to the line of its ``id`` entry, for one ``.tests`` file."""
    found: dict[str, int] = {}
    try:
        lines = _read(path).decode("utf-8").splitlines()
    except (OSError, ValueError):
        return found
    for number, line in enumerate(lines, start=1):
        for match in _ID_ENTRY.finditer(line):
            found.setdefault(match.group(1), number)
    return found


#: With a body: a prototype is not where the test is.
_DEFINITION = re.compile(r"\bvoid\s+ectt_test_(\w+)\s*\(\s*(?:void\s*)?\)\s*\{")
_COMMENT_OR_STRING = re.compile(r"""//[^\n]*|/\*.*?\*/|"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'""", re.DOTALL)


#: How much a preprocessor branch can be trusted to be compiled.
_DEAD, _UNKNOWN, _LIVE = 0, 1, 2
_DIRECTIVE = re.compile(r"\s*#\s*(\w+)(.*)")
_CONSTANT = re.compile(r"(!?)\(*(0[xX][0-9a-fA-F]+|\d+)[uUlL]*\)*")


def _condition(text: str) -> int:
    # shortcut: only a lone integer constant is evaluated; macros need the build's defines,
    # which are not known here.
    match = _CONSTANT.fullmatch("".join(text.split()))
    if match is None:
        return _UNKNOWN
    negate, number = match.groups()
    return _LIVE if bool(number.strip("0xX")) != bool(negate) else _DEAD


def _line_states(lines: list[str]) -> list[int]:
    """Per line: inside a branch that is never, maybe or always compiled."""
    open_ifs: list[tuple[int, int]] = []  # (this branch, the surest branch so far)
    states: list[int] = []
    for line in lines:
        match = _DIRECTIVE.match(line)
        name, rest = match.groups() if match else ("", "")
        if name in ("if", "ifdef", "ifndef"):
            here = _condition(rest) if name == "if" else _UNKNOWN
            open_ifs.append((here, here))
        elif name in ("elif", "elifdef", "elifndef", "else") and open_ifs:
            taken = open_ifs[-1][1]
            value = _LIVE if name == "else" else _condition(rest) if name == "elif" else _UNKNOWN
            here = min(value, _LIVE - taken)
            open_ifs[-1] = (here, max(taken, value))
        elif name == "endif" and open_ifs:
            open_ifs.pop()
        states.append(min((here for here, _ in open_ifs), default=_LIVE))
    return states


def _definition_lines(path: Path) -> dict[str, int]:
    """Hand-written test name to the line that defines it, for one harness; 0 when ambiguous."""
    try:
        text = _read(path).decode("utf-8", errors="replace")
    except (OSError, ValueError):
        return {}
    # Comments and literals emptied, every line kept in place.
    text = _COMMENT_OR_STRING.sub(lambda match: " " + "\n" * match.group().count("\n"), text)
    states = _line_states(text.split("\n"))
    found: dict[str, tuple[int, int]] = {}  # name: (state, line)
    line, seen = 1, 0
    for match in _DEFINITION.finditer(text):
        line, seen = line + text.count("\n", seen, match.start()), match.start()
        name, state = match.group(1), states[line - 1]
        best = found.get(name, (_DEAD, 0))[0]
        if state > best:
            found[name] = (state, line)
        elif state == best == _UNKNOWN:
            found[name] = (state, 0)  # two maybes: opening either would be a guess
    return {name: number for name, (_, number) in found.items()}


def _locate(sources: _Sources, reported: str, line: int, run: _Run, case_id: str, cases_file: str) -> tuple[str, int]:
    """The file and line to open for a failure, or ``("", 0)``.

    A generated check names no source: the case that states the expectation is opened.
    """
    if reported == _GENERATED:
        return (cases_file, sources.case_line(cases_file, case_id)) if cases_file else ("", 0)
    key = (reported, run.harness, tuple(run.sources))
    if key not in sources.located:
        sources.located[key] = _find_reported(sources, reported, run)
    found = sources.located[key]
    return (found, line) if found else ("", 0)


def _find_reported(sources: _Sources, reported: str, run: _Run) -> str:
    """The file ``reported`` names, or ``""``.

    It is matched against what the run was built from (exactly, then by its end), then against
    the files beside the harness and under the project root.
    """
    root = sources.root
    wanted = _as_reported(reported).removeprefix("./")
    built = [run.harness, *run.sources]
    for candidate in built:
        if wanted in (_as_reported(candidate), _as_reported(str(root / candidate))):
            return candidate
    for candidate in built:
        if _as_reported(str(root / candidate)).endswith("/" + wanted):
            return candidate
    beside = sources.beside(run.harness)
    for base in (Path(run.harness).parent, Path()):
        relative = base / reported
        path = root / relative
        try:
            inside = path.resolve().is_relative_to(root) or relative.is_absolute()
            if inside and path.is_file():
                real = path.resolve()
                return (real.relative_to(root) if real.is_relative_to(root) else real).as_posix()
        except (OSError, ValueError):
            continue
    # A name with blanks in it only matches after the same mangling.
    for candidate in beside:
        full = _as_reported(str(root / candidate))
        if wanted in (full, _as_reported(Path(candidate).name)) or full.endswith("/" + wanted):
            return candidate
    return ""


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
        if case is None and sources.digest(run.harness) != run.record.test_digest:
            node.mark_stale(f"the result ({run.record.outcome}) is for an older version of the harness")
            outcome = "not_run"
        changed = sorted(p for p, digest in run.sources.items() if sources.digest(p) != digest)
        if changed:
            node.mark_stale(f"the result ({run.record.outcome}) is from before {', '.join(changed)} changed")
            outcome = "not_run"
        if outcome == "fail":
            for failure in run.record.failures:
                where, number = _locate(
                    sources, failure.location.file, failure.location.line, run, test_id, cases_file
                )
                node.failures.append(
                    {
                        "assertion": failure.assertion,
                        "expected": failure.expected,
                        "actual": failure.actual,
                        "reported": f"{failure.location.file}:{failure.location.line}",
                        "file": where,
                        "line": number,
                    }
                )
        for failure in run.record.failures:
            node.notes.append(
                f"{failure.assertion}: expected {failure.expected}, got {failure.actual} "
                f"({failure.location.file}:{failure.location.line})"
            )
    node.outcome = outcome
    node.case = case
    if run is not None and outcome != "not_run":
        node.digest, node.execution, node.ran_at = run.record.test_digest, run.execution, run.ran_at
    if case is not None:
        node.source_file, node.source_line = cases_file, sources.case_line(cases_file, test_id)
    elif run is not None and run.harness:
        node.source_file = run.harness
        node.source_line = sources.definition_line(run.harness, test_id)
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
            node.branch_covered += child.branch_covered
            node.branch_total += child.branch_total
            node.function_covered += child.function_covered
            node.function_total += child.function_total


def build_tree(
    project: Project, model: AnalysisModel | None = None, lost: list[str] | None = None
) -> tuple[Node, list[str]]:
    """The whole tree of ``project`` and what could not be read.

    ``lost`` gets what may hide a result, so a caller that gives a verdict can refuse to.
    """
    lost = [] if lost is None else lost
    problems: list[str] = []
    root = Node(id="project", kind="project", name=project.name, file="ectt.project")
    root_path = project.root.resolve()
    sources = _Sources(project.root)
    cases = load_cases(project.root, problems)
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
            lost.append(f"environment {entry.name}: {entry.problem}")
            continue
        results_dir = output / entry.name / "results"
        before = len(problems)
        units = _environment_units(project, entry.environment, problems)
        lost.extend(problems[before:])  # an unread scope drops its units and their results
        used_units.update(units)
        unread: list[str] = []
        ran = _load_results(results_dir, problems, unread)
        unread += (why for unit in units if unit in ran for why in ran[unit].lost)
        # Results of a file the environment spells another way would be left out without a word.
        for unit in units:
            recorded = _recorded_name(root_path, unit)
            if recorded != unit and recorded in ran and recorded not in units:
                unread.append(
                    f"results are recorded for {recorded}, which the environment or its scope names {unit}: "
                    f"name it {recorded} there and in its test cases"
                )
        lost.extend(f"environment {entry.name}: {why}" for why in unread)
        coverage = _load_unit_coverage(
            results_dir,
            project,
            {unit: [unit, *sorted(ran[unit].sources if unit in ran else ())] for unit in units},
            problems,
            frozenset().union(*(current.superseded for current in ran.values())),
            sources,
        )
        for unit in units:
            current = ran.get(unit, _Current())
            unit_node = Node(
                id=f"{env_node.id}/unit:{unit}",
                kind="unit",
                name=unit,
                environment=entry.name,
                unit=unit,
                file=unit,
            )
            env_node.children.append(unit_node)
            unit_node.unit_coverage = coverage.get(unit)
            if sources.digest(unit) is None:
                unit_node.mark_stale("the source file is missing")
            elif unit in digests and sources.digest(unit) != digests[unit]:
                unit_node.mark_stale("the source changed since it was analysed")
            if coverage.get(unit, UnitCoverage("", {}, False)).outdated:
                unit_node.mark_stale("coverage measured before the source changed is left out")
            if current.note:
                unit_node.notes.append(current.note)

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
                holder.children.append(
                    _case_node(holder, case_id, current.runs.get(case_id), case, path, sources)
                )

            removed = sorted((current.cases & current.runs.keys()) - own_cases.keys())
            if removed:
                unit_node.mark_stale(
                    f"results of case(s) that no longer exist or cannot be read: {', '.join(removed)}"
                )
            hand_written = [
                _case_node(unit_node, test_id, current.runs.get(test_id), None, "", sources)
                for test_id in current.hand_written
                if test_id not in own_cases
            ]

            unit_lines = _tree_lines(coverage[unit]) if unit in coverage else {}
            for names, covered in unit_lines.values():
                for function_name in filter(None, names):
                    holder = function_node(function_name, parent=unit_node, known=functions)
                    holder.total += 1
                    holder.covered += int(covered)
            current_coverage = coverage[unit]
            metric_file = GcovFile(file=unit, lines=tuple(current_coverage.lines.values()), functions=current_coverage.functions)
            branches = branch_coverage((metric_file,))
            function_metric = function_coverage((metric_file,))
            unit_node.branch_covered, unit_node.branch_total = branches.covered, branches.total or 0
            unit_node.function_covered, unit_node.function_total = function_metric.covered, function_metric.total or 0
            unit_node.total = len(unit_lines)
            unit_node.covered = sum(int(covered) for _name, covered in unit_lines.values())

            for name in sorted(functions):
                _aggregate(functions[name])
                unit_node.children.append(functions[name])
            unit_node.children.extend(hand_written)
            _aggregate(unit_node)
        _aggregate(env_node)
    _aggregate(root)

    for unit in sorted(set(cases) - used_units):
        recorded = _recorded_name(root_path, unit)
        if recorded != unit and recorded in used_units:  # their file is built, under its own name
            lost.append(f"test cases name the unit {unit}, which is {recorded}: name it {recorded} in the .tests files")
    problems.extend(
        f"{len(cases[unit])} test case(s) for {unit} are in no environment"
        for unit in sorted(set(cases) - used_units)
    )
    return root, problems


@dataclass(frozen=True)
class UnitAnnotation:
    """One unit's per-line coverage status in one environment (TOOL-UIX-250).

    ``measured`` is False when no per-line status is given, and ``reason`` says why: ``no_coverage_data``,
    ``stale`` (only coverage measured before the source changed exists; old line numbers are not applied)
    or ``source_missing``. When some current coverage exists beside stale coverage, the lines are the
    current ones and ``stale`` is True, the same as the tree, which counts the current coverage too.
    """

    environment: str
    unit: str
    file: str  # the gcov file the lines came from; "" when none
    measured: bool
    reason: str  # "" when measured; otherwise why there are no lines
    #: Some coverage was measured before the source changed and is left out; the lines are the current ones.
    stale: bool
    lines: tuple[AnnotatedLine, ...]
    problems: tuple[str, ...]
    #: Something is recorded as justified for this unit, lines or conditions, valid or not.
    justified: bool = False
    #: The ids of those that no longer apply: the source, an included file, a flag or the way it is compiled changed.
    invalidated: tuple[str, ...] = ()
    #: The ids of those that are not counted because what was compiled cannot be told; ``problems`` says so.
    unverifiable: tuple[str, ...] = ()


def environment_units(project: Project, name: str) -> list[str] | None:
    """The units of the usable environment ``name``, or None when there is no such environment."""
    problems: list[str] = []
    for entry in list_environments(project):
        if entry.name == name and entry.environment is not None:
            return _environment_units(project, entry.environment, problems)
    return None


def _built_from(project: Project, unit: str, document: Path) -> str:
    """The digest of what ``document`` measured ``unit`` compiled from; "" when that cannot be told.

    ``CHANGED_SINCE_RUN`` when a file is no longer what the run compiled, whatever its time stamp says.
    """
    if document.name != PUBLISHED:
        return ""  # copied in by hand: no run says how it was built
    try:
        compiled = json.loads(_read(document.with_name(INPUTS_NAME)))["compiled"]
        files = dict(compiled["files"][unit])  # the sources and argument files, as the run read them
        how = dict(compiled["how"][unit])
        now = {name: source_digest(project, name) for name in files}
        if not files or None in files.values() or None in now.values() or how.get("lines", "") is None:
            return ""
        if now != files:
            return CHANGED_SINCE_RUN
        text = canonical_json({"cflags": compiled["cflags"], "files": files, "how": how})
    except (EcttError, OSError, ValueError, KeyError, TypeError):
        return ""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def build_digest(project: Project, unit: str, documents: Collection[Path]) -> str:
    """What a justification of ``unit`` binds to, for coverage read from ``documents`` (TOOL-COV-150).

    The digest of the files the run compiled the unit from (those it took arguments from too), their line
    endings as ``\\n``, the compiler flags it was given, whether the unit was compiled inside the harness and,
    for a unit that uses ``__has_include``, the lines its conditionals kept. It is "" when that cannot be told:
    a document without a run record, a file that is gone or cannot be read, or runs that were built differently.
    """
    found = {_built_from(project, unit, document) for document in documents}
    return found.pop() if len(found) == 1 else ""


def judged(records: Iterable[Justification], digest: str) -> tuple[tuple[Justification, str], ...]:
    """Each record with what it is for coverage whose ``build_digest`` is ``digest``, as a report lists it."""
    return tuple(
        (record, ("valid" if record.source_digest == digest else "invalidated") if digest else "unverifiable")
        for record in records
    )


def unit_annotation(project: Project, environment: str, unit: str) -> UnitAnnotation:
    """Per-line status of ``unit`` in ``environment``: covered, partial, uncovered or justified.

    A line no test ran is ``justified`` when a recorded justification of what was compiled covers it; the tree's
    counts do not change, so justified is never counted as covered. A damaged store is an error.
    The lines come from the loader the tree's counts use, so the two agree.
    """
    problems: list[str] = []
    records = tuple(record for record in load_justifications(project) if record.file == unit)
    justified = bool(records)

    def answer(
        file: str, reason: str, outdated: bool, lines: tuple[AnnotatedLine, ...] = (), digest: str | None = None
    ) -> UnitAnnotation:
        # None: there is no coverage document to judge a record against, so nothing is said about it.
        lapsed = tuple(sorted(r.id for r in records if digest and r.source_digest != digest))
        unknown = tuple(sorted(r.id for r in records)) if digest == "" else ()
        if unknown:
            problems.append(text_for("rep.tree.justification_unverifiable", ids=", ".join(unknown)))
        return UnitAnnotation(
            environment, unit, file, not reason, reason, outdated, lines, tuple(problems), justified, lapsed, unknown
        )

    if not (project.root / unit).is_file():
        # The tree marks such a unit stale; so does this, rather than measuring against a file that is gone.
        return answer("", "source_missing", False)
    coverage = unit_coverage(project, environment, unit, problems)
    # No store, no extra file checks.
    digest = build_digest(project, unit, coverage.documents) if records and coverage.documents else None
    if not coverage.lines:
        return answer("", "stale" if coverage.outdated else "no_coverage_data", coverage.outdated, digest=digest)
    numbered = tuple(coverage.lines[number] for number in sorted(coverage.lines))
    document = GcovDocument(
        format_version="", gcc_version="", data_file="", files=(GcovFile(file=unit, lines=numbered),)
    )
    annotated = annotate_coverage(document, records if digest else (), {unit: digest or ""})
    return answer(coverage.file, "", coverage.outdated, annotated.files[0].lines, digest)


def unit_coverage(project: Project, environment: str, unit: str, problems: list[str]) -> UnitCoverage:
    """``unit``'s current coverage in ``environment``, merged over its runs as the tree merges it."""
    results_dir = output_root_of(project) / environment / "results"
    ran = _load_results(results_dir, problems)
    sources = [unit, *sorted(ran[unit].sources if unit in ran else ())]
    superseded = frozenset().union(*(current.superseded for current in ran.values()))
    coverage = _load_unit_coverage(results_dir, project, {unit: sources}, problems, superseded)[unit]
    if coverage.outdated:
        problems.append("coverage measured before the source changed is left out")
    return coverage


def find_node(root: Node, node_id: str) -> Node | None:
    return next((node for node in root.walk() if node.id == node_id), None)


def filter_tree(
    node: Node, *, match: str = "", status: str = "", coverage_below: float | None = None
) -> Node | None:
    """``node`` pruned to what matches every given condition, with the ancestors of each match.

    ``status`` is an outcome (some test of the node has it), ``stale``, or ``untested``.
    ``coverage_below`` keeps measured coverage strictly below that percentage; a node without
    data never matches it. A node that matches with no matching descendant keeps those that meet
    the status and coverage conditions.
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
    if not kept:
        # The node itself matched. A name match shows what is under it, but the status and
        # coverage conditions still hold there.
        kept = [
            found
            for child in node.children
            if (found := filter_tree(child, status=status, coverage_below=coverage_below)) is not None
        ]
    pruned.children = kept
    return pruned

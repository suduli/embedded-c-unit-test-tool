"""Multi-file analysis run over a compilation database (WP-ANA-07).

Each C entry is parsed on its own, in worker processes when more than one job is
asked for; a per-unit failure becomes a failed unit and the run goes on. The compiler named in the database is never executed.

Sources are parsed by their project-relative name, and the path arguments of an
entry are made absolute against that entry's directory, so the model does not
depend on where the tool was started.

Satisfies: TOOL-PAR-130.
"""

from __future__ import annotations

import multiprocessing
import os
import threading
import time
from collections.abc import Callable, Sequence
from concurrent.futures import ProcessPoolExecutor
from concurrent.futures.process import BrokenProcessPool
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ectt.ana.cache import AnalysisCache
from ectt.ana.errors import FrontendParseError
from ectt.ana.frontend import parse
from ectt.ana.model import AnalysisUnit, ParsedTranslationUnit
from ectt.ana.persist import PER_UNIT_FAILURES, failed_unit_from_error, unit_from_parsed
from ectt.ing.model import CompilationDatabase

__all__ = [
    "AnalysisRun",
    "analyze_database",
]

# Longest first, so that a joined form is not read as a shorter flag.
_PATH_FLAGS = ("-idirafter", "-isysroot", "-isystem", "-imacros", "-include", "-iquote", "--sysroot", "-I")


@dataclass(frozen=True)
class AnalysisRun:
    """The units to assemble, and the entries left out with the reason."""

    units: tuple[AnalysisUnit, ...]
    skipped: tuple[tuple[str, str], ...]


def _absolute_paths(arguments: Sequence[str], directory: Path) -> list[str]:
    """The arguments with every path-flag value resolved against ``directory``."""
    result: list[str] = []
    value_follows = False
    for token in arguments:
        if value_follows:
            result.append((directory / token).as_posix())
            value_follows = False
            continue
        flag = next((item for item in _PATH_FLAGS if token.startswith(item)), None)
        if flag is None:
            result.append(token)
        elif token == flag:
            result.append(token)
            value_follows = True
        else:
            joint = "=" if token[len(flag) :].startswith("=") else ""
            value = token[len(flag) + len(joint) :]
            result.append(f"{flag}{joint}{(directory / value).as_posix()}")
    return result


def _dependencies(parsed: ParsedTranslationUnit, root: Path, args: Sequence[str]) -> tuple[list[str], list[str]]:
    """The files the unit read, and the directories in which a new header could change that."""
    files = [(root / item.include.name).as_posix() for item in parsed.translation_unit.get_includes()]
    # -include/-imacros name a file directly; -imacros is not reported as an inclusion.
    for index, token in enumerate(args):
        if token in ("-include", "-imacros") and index + 1 < len(args):
            files.append((root / args[index + 1]).as_posix())
    directories = [*parsed.include_dirs, *(Path(name).parent.as_posix() for name in files)]
    inside = [name for name in directories if Path(name).resolve().is_relative_to(root)]
    inside.append((root / parsed.source_path).parent.as_posix())
    return files, inside


def _analyze_one(
    source: str,
    args: Sequence[str],
    root: Path,
    language_standard: str | None,
    system_include_dirs: Sequence[str],
) -> tuple[AnalysisUnit, list[str], list[str], int]:
    """One unit, what it depends on and when its parse began; a per-unit failure is a failed unit."""
    started = time.time_ns()
    try:
        parsed = parse(
            source,
            args=args,
            working_directory=root,
            language_standard=language_standard,
            system_include_dirs=system_include_dirs,
        )
        unit = unit_from_parsed(parsed)
        if unit.status != "parsed":
            return unit, [], [], started
        return (unit, *_dependencies(parsed, root, args), started)
    except PER_UNIT_FAILURES as exc:
        return failed_unit_from_error(source, exc), [], [], started


def _exit_with_parent() -> None:
    """Worker initialiser: a parent that is killed must not leave its parsers running."""
    parent = multiprocessing.parent_process()

    def watch() -> None:
        assert parent is not None
        parent.join()
        os._exit(1)

    threading.Thread(target=watch, daemon=True).start()


def _pool(workers: int) -> ProcessPoolExecutor:
    # Spawn everywhere: a fork would copy the parent's libclang state.
    return ProcessPoolExecutor(
        max_workers=workers, mp_context=multiprocessing.get_context("spawn"), initializer=_exit_with_parent
    )


def _run_parallel(worker: Callable[..., Any], tasks: Sequence[tuple[Any, ...]], jobs: int) -> list[Any]:
    """``worker(*task)`` for every task, in task order; ``None`` for a task that kills its process.

    A crashed process breaks the whole pool, so what is left is then run one process per task
    to find the one that crashes. Leaving early (cancel, error) stops the pool.
    """
    results: list[Any] = [None] * len(tasks)
    finished: set[int] = set()
    pool = _pool(max(1, min(jobs, len(tasks))))
    try:
        futures = [pool.submit(worker, *task) for task in tasks]
        for index, future in enumerate(futures):
            try:
                results[index] = future.result()
                finished.add(index)
            except BrokenProcessPool:
                continue
    finally:
        pool.shutdown(wait=True, cancel_futures=True)
    for index, task in enumerate(tasks):
        if index in finished:
            continue
        with _pool(1) as alone:
            try:
                results[index] = alone.submit(worker, *task).result()
            except BrokenProcessPool:
                results[index] = None
    return results


def analyze_database(
    database: CompilationDatabase,
    root: Path,
    *,
    system_include_dirs: Sequence[str] = (),
    cache: AnalysisCache | None = None,
    jobs: int = 1,
) -> AnalysisRun:
    """Parse every C entry of a database ingested with ``project_root=root``.

    A source listed more than once is analysed with its first entry only. With a cache, a unit
    whose inputs are unchanged is read from it instead of parsed. With ``jobs`` above 1 the
    other units are parsed in that many processes; the result is the same.
    """
    root = root.resolve()
    units: list[AnalysisUnit | None] = []
    skipped: list[tuple[str, str]] = []
    seen: set[str] = set()
    misses: list[int] = []
    tasks: list[tuple[str, list[str], Path, str | None, tuple[str, ...]]] = []
    keys: list[tuple[list[str], str | None, list[str]]] = []
    for entry in database:
        source = entry.source_path
        if not source.lower().endswith(".c"):
            skipped.append((source, "not_a_c_source"))
            continue
        if source in seen:
            skipped.append((source, "duplicate_entry"))
            continue
        seen.add(source)
        args = _absolute_paths(entry.arguments, root / entry.working_directory)
        key = (args, entry.language_standard, list(system_include_dirs))
        units.append(cache.load(source, key) if cache is not None else None)
        if units[-1] is None:
            misses.append(len(units) - 1)
            tasks.append((source, args, root, entry.language_standard, tuple(system_include_dirs)))
            keys.append(key)

    if jobs > 1 and len(tasks) > 1:
        results = _run_parallel(_analyze_one, tasks, jobs)
    else:
        results = [_analyze_one(*task) for task in tasks]
    for index, task, key, result in zip(misses, tasks, keys, results, strict=True):
        source = task[0]
        if result is None:
            crash = FrontendParseError(f"the parser process crashed on '{source}'", path=source, reason="worker_crashed")
            units[index] = failed_unit_from_error(source, crash)
            continue
        unit, files, directories, started = result
        units[index] = unit
        if cache is not None:
            cache.store(source, key, unit, files, directories, started)
    return AnalysisRun(units=tuple(u for u in units if u is not None), skipped=tuple(skipped))

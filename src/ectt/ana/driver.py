"""Multi-file analysis run over a compilation database (WP-ANA-07).

Each C entry is parsed on its own; a per-unit failure becomes a failed unit and
the run goes on. The compiler named in the database is never executed.

Sources are parsed by their project-relative name, and the path arguments of an
entry are made absolute against that entry's directory, so the model does not
depend on where the tool was started.

Satisfies: TOOL-PAR-130.
"""

from __future__ import annotations

import time
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from ectt.ana.cache import AnalysisCache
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


def analyze_database(
    database: CompilationDatabase,
    root: Path,
    *,
    system_include_dirs: Sequence[str] = (),
    cache: AnalysisCache | None = None,
) -> AnalysisRun:
    """Parse every C entry of a database ingested with ``project_root=root``.

    A source listed more than once is analysed with its first entry only. With a cache, a unit
    whose inputs are unchanged is read from it instead of parsed.
    """
    root = root.resolve()
    units: list[AnalysisUnit] = []
    skipped: list[tuple[str, str]] = []
    seen: set[str] = set()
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
        unit = cache.load(source, key) if cache is not None else None
        if unit is None:
            unit, files, directories, started = _analyze_one(
                source, args, root, entry.language_standard, system_include_dirs
            )
            if cache is not None:
                cache.store(source, key, unit, files, directories, started)
        units.append(unit)
    return AnalysisRun(units=tuple(units), skipped=tuple(skipped))

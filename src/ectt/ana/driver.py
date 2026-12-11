"""Multi-file analysis run over a compilation database (WP-ANA-07).

Each C entry is parsed on its own; a per-unit failure becomes a failed unit and
the run goes on. The compiler named in the database is never executed.

Sources are parsed by their project-relative name, and the path arguments of an
entry are made absolute against that entry's directory, so the model does not
depend on where the tool was started.

Satisfies: TOOL-PAR-130.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from ectt.ana.frontend import ParsedTranslationUnit, parse
from ectt.ana.model import AnalysisUnit
from ectt.ana.persist import PER_UNIT_FAILURES, failed_unit_from_error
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

    units: tuple[AnalysisUnit | ParsedTranslationUnit, ...]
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


def analyze_database(
    database: CompilationDatabase,
    root: Path,
    *,
    system_include_dirs: Sequence[str] = (),
) -> AnalysisRun:
    """Parse every C entry of a database ingested with ``project_root=root``.

    A source listed more than once is analysed with its first entry only.
    """
    root = root.resolve()
    units: list[AnalysisUnit | ParsedTranslationUnit] = []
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
        try:
            units.append(
                parse(
                    source,
                    args=_absolute_paths(entry.arguments, root / entry.working_directory),
                    working_directory=root,
                    language_standard=entry.language_standard,
                    system_include_dirs=system_include_dirs,
                )
            )
        except PER_UNIT_FAILURES as exc:
            units.append(failed_unit_from_error(source, exc))
    return AnalysisRun(units=tuple(units), skipped=tuple(skipped))

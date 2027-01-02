# implements: TOOL-UIX-250, TOOL-UIX-280
"""The Coverage tab without Qt: which units can be annotated, and what the engine's answer says.

The per-line status comes from ``coverage-annotate``. The window parses no gcov itself: a front-end
holds no capability of its own (SDD-002 §9.3), so the engine's answer is all it shows.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ectt.api.catalogue import default_catalogue
from ectt.bld.hostcoverage import PUBLISHED
from ectt.core.errors import EcttError
from ectt.core.text import message as text_for
from ectt.cov import read_gcov_document
from ectt.gui.commandline import build_argv
from ectt.gui.engine import call
from ectt.rep.tree import INPUTS_NAME, Node, unit_key

__all__ = ["LOW_COVERAGE", "Annotation", "annotate", "annotation_from", "last_document", "percent", "report_argv", "unit_choices"]

#: Below this many percent the window writes "low" beside a figure. A display hint, not a project's threshold.
LOW_COVERAGE = 80


@dataclass(frozen=True)
class Annotation:
    measured: bool
    reason: str  # "" when measured; "no_coverage_data", "stale" or "source_missing" otherwise
    rows: tuple[tuple[int, int, str], ...]  # (line number, count, status) in line order
    error: str  # why the engine refused the request, "" otherwise
    problems: tuple[str, ...]
    stale: bool = False  # some coverage was measured before the source changed and is left out
    invalidated: int = 0  # justifications that no longer apply: the source or the build changed since
    unverifiable: int = 0  # justifications not counted: what was compiled cannot be told
    one_way: frozenset[int] = frozenset()  # lines that ran, whose decision has not gone every way

    @property
    def covered(self) -> int:
        """Lines executed at all, covered or partial: the same figure the tree's coverage counts."""
        return sum(status in ("covered", "partial") for _line, _count, status in self.rows)


def percent(covered: int, total: int) -> str:
    """The figure to one decimal, rounded down so that 100.0 means every line; "" when nothing was measured."""
    if not total:
        return ""
    tenths = 1000 * covered // total
    return f"{tenths // 10}.{tenths % 10}"


def unit_choices(root: Node) -> dict[str, list[str]]:
    """Environment name to its units, as the loaded tree lists them."""
    choices: dict[str, set[str]] = {}
    for node in root.walk():
        if node.kind == "unit" and node.environment:
            choices.setdefault(node.environment, set()).add(node.unit)
    return {environment: sorted(units) for environment, units in sorted(choices.items())}


def annotation_from(data: dict[str, Any]) -> Annotation:
    """Read the ``coverage-annotate`` document. The status words are the engine's, shown as given."""
    rows = tuple((int(line["line_number"]), int(line["count"]), str(line["status"])) for line in data["lines"])
    return Annotation(
        bool(data["measured"]), str(data["reason"]), rows, "", tuple(str(p) for p in data["problems"]),
        bool(data["stale"]), len(data.get("invalidated", ())), len(data.get("unverifiable", ())),
        frozenset(int(line["line_number"]) for line in data["lines"]
                  if (ways := line.get("branches")) and ways["covered"] < ways["total"]),
    )


def annotate(root: str, environment: str, unit: str) -> Annotation:
    """Ask the engine for ``unit``'s line status; a refusal is returned as text, not raised."""
    result = call(["coverage-annotate", "--root", root, "--environment", environment, "--unit", unit])
    if not result.ok or not isinstance(result.data, dict):
        return Annotation(False, "", (), result.error or text_for("gui.coverage.no_answer"), ())
    return annotation_from(result.data)


def last_document(root: str, output: Path, environment: str, unit: str) -> tuple[Path | None, str]:
    """``(the unit's newest published coverage document, "")``, or ``(None, why there is none to report)``.

    ``why`` is ``no_coverage``, ``older_run`` (a later run published nothing) or ``stale`` (the source changed).
    """
    results = output / environment / "results" / unit_key(unit)
    published = {path: path.stat().st_mtime_ns for path in results.rglob(PUBLISHED)}
    if not published:
        return None, "no_coverage"
    document = max(published, key=lambda path: published[path])
    # A run writes its inputs record before it publishes, so a newer record belongs to a later run.
    if any(path.stat().st_mtime_ns > published[document] for path in results.rglob(INPUTS_NAME)):
        return None, "older_run"
    source = Path(root) / unit
    if not source.is_file() or source.stat().st_mtime_ns > published[document] or _inputs_changed(root, document):
        return None, "stale"
    return document, ""


def _inputs_changed(root: str, document: Path) -> bool:
    """Whether a header, stub or further source the run recorded beside ``document`` is different now."""
    record = document.with_name(INPUTS_NAME)
    if not record.is_file():
        return False
    try:
        sources = json.loads(record.read_text(encoding="utf-8")).get("sources", {})
        return any(hashlib.sha256((Path(root) / name).read_bytes()).hexdigest() != digest
                   for name, digest in sources.items())
    except (OSError, ValueError, AttributeError):
        return True


def report_argv(root: str, analysis: str, unit: str, document: Path, html: Path | None = None) -> list[str]:
    """``coverage-run`` arguments that measure ``document``; with ``html``, also into the report of ``unit``."""
    values: dict[str, str | bool] = {
        "--source": unit, "--root": root, "--config": "gcc", "--gcov": str(document),
        "--analysis": analysis, "--html": str(html) if html else "",
    }
    # MC/DC is only reported for a named compiler version: the one the document records. A document that
    # cannot be read is left to coverage-run, which says what is wrong with it.
    with contextlib.suppress(EcttError, OSError, ValueError):
        values["--version-text"] = f"gcc {read_gcov_document(document.read_bytes()).gcc_version}"
    return build_argv(default_catalogue().get("coverage-run"), values)

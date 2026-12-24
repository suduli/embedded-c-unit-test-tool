# implements: TOOL-UIX-250, TOOL-UIX-280
"""The Coverage tab without Qt: which units can be annotated, and what the engine's answer says.

The per-line status comes from ``coverage-annotate``. The window parses no gcov itself: a front-end
holds no capability of its own (SDD-002 §9.3), so the engine's answer is all it shows.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from ectt.core.text import message as text_for
from ectt.gui.engine import call
from ectt.rep.tree import Node

__all__ = ["LOW_COVERAGE", "Annotation", "annotate", "annotation_from", "percent", "unit_choices"]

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
        bool(data["stale"]),
    )


def annotate(root: str, environment: str, unit: str) -> Annotation:
    """Ask the engine for ``unit``'s line status; a refusal is returned as text, not raised."""
    result = call(["coverage-annotate", "--root", root, "--environment", environment, "--unit", unit])
    if not result.ok or not isinstance(result.data, dict):
        return Annotation(False, "", (), result.error or text_for("gui.coverage.no_answer"), ())
    return annotation_from(result.data)

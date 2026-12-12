"""Per-test results and run progress without Qt (TOOL-UIX-210, TOOL-UIX-220).

The rows come from the loaded ``project-tree``; progress from the JSON lines
``build-run --progress`` writes.
"""

from __future__ import annotations

import json
from dataclasses import dataclass

from ectt.rep.tree import Node

__all__ = ["ResultRow", "RunProgress", "result_rows"]

_FAILED = ("fail", "error", "timeout")


@dataclass(frozen=True)
class ResultRow:
    """One failure of a test, or the test itself when it has none."""

    environment: str
    unit: str
    test: str
    outcome: str
    stale: bool
    assertion: str = ""
    expected: str = ""
    actual: str = ""
    file: str = ""  # what to open; "" when there is nothing
    line: int = 0
    reported: str = ""


def result_rows(tree: Node, *, failures_only: bool = False) -> list[ResultRow]:
    """Every test of ``tree`` in tree order. An error or timeout has no assertion: it opens the test."""
    rows: list[ResultRow] = []
    for node in tree.walk():
        if node.kind != "case" or (failures_only and node.outcome not in _FAILED):
            continue
        common = (node.environment, node.unit, node.test_id, node.outcome, node.stale)
        if node.failures:
            rows.extend(
                ResultRow(*common, f["assertion"], f["expected"], f["actual"], f["file"], f["line"], f["reported"])
                for f in node.failures
            )
        else:
            rows.append(
                ResultRow(*common, file=node.source_file or node.file, line=node.source_line)
            )
    return rows


class RunProgress:
    """How far a run of several units is, from what was planned and what the engine reports."""

    def __init__(self, planned: list[int]) -> None:
        self._totals = list(planned)  # per unit; replaced by the engine's own count
        self._done = [0] * len(planned)
        self.unit = 0
        self.current = ""
        self.building = False

    def start_unit(self, unit: int) -> None:
        self.unit, self.current, self.building = unit, "", False

    @property
    def total(self) -> int:
        return sum(self._totals)

    @property
    def done(self) -> int:
        return sum(self._done)

    def finish_unit(self) -> None:
        """The unit is over, however it ended: nothing of it is still to come."""
        self._done[self.unit] = self._totals[self.unit]
        self.current, self.building = "", False

    def feed(self, line: str) -> bool:
        """Take one line of ``build-run``'s error output; False when it is not a progress line."""
        if not line.startswith('{"ectt_progress"'):
            return False
        try:
            data = json.loads(line)["ectt_progress"]
            event = data["event"]
            if event == "build":
                self.building = True
                return True
            index, total, test = int(data["index"]), int(data["total"]), str(data["test"])
        except (json.JSONDecodeError, KeyError, TypeError, ValueError):
            return False
        self.building = False
        self._totals[self.unit] = total
        self._done[self.unit] = index if event == "done" else index - 1
        self.current = test if event == "start" else ""
        return True

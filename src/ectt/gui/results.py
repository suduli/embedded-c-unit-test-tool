"""Per-test results and run progress without Qt (TOOL-UIX-210, TOOL-UIX-220).

The rows come from the loaded ``project-tree``; progress from the JSON lines
``build-run --progress`` writes.
"""

from __future__ import annotations

import json
from dataclasses import dataclass

from ectt.rep.tree import OUTCOMES, PROGRESS_VERSION, Node

__all__ = ["FinishedTest", "ResultRow", "RunOutcome", "RunProgress", "result_rows"]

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


@dataclass(frozen=True)
class FinishedTest:
    """One test of a run, as soon as the engine reports it."""

    environment: str
    unit: str
    test: str
    outcome: str


@dataclass(frozen=True)
class RunOutcome:
    """How a run ended. Only outcomes the engine reported are counted; the rest of ``total`` did not run."""

    counts: dict[str, int]
    total: int
    seconds: float
    cancelled: bool = False
    unrun: tuple[str, ...] = ()  # units that reported no test at all: they were refused, not built or not started
    unread: tuple[str, ...] = ()  # test files that could not be read whole, so their tests are not in ``total``

    @property
    def not_run(self) -> int:
        return max(self.total - sum(n for outcome, n in self.counts.items() if outcome != "not_run"), 0)

    @property
    def clean(self) -> bool:
        """Every planned test ran and passed, and no test is missing from the plan."""
        return not self.cancelled and not self.unrun and not self.unread and self.total > 0 and self.counts["pass"] == self.total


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
        self.counts = dict.fromkeys(OUTCOMES, 0)
        self.finished: tuple[str, str] | None = None  # (test, outcome) of the line last fed, when it ended a test
        self._reported = [0] * len(planned)

    @property
    def unrun(self) -> list[int]:
        """The units that reported no test although some were planned."""
        return [i for i, (seen, total) in enumerate(zip(self._reported, self._totals, strict=True)) if total and not seen]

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
        self.finished = None
        if not line.startswith('{"ectt_progress"'):
            return False
        try:
            data = json.loads(line)["ectt_progress"]
            if data.get("v", PROGRESS_VERSION) != PROGRESS_VERSION:
                return False  # a format this window does not know: show the line as it is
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
        if event == "done":
            outcome = str(data.get("outcome", ""))
            self._reported[self.unit] += 1
            if outcome in self.counts:
                self.counts[outcome] += 1
            self.finished = (test, outcome)
        return True

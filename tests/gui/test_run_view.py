# verifies: TOOL-UIX-120, TOOL-UIX-210, TOOL-UIX-220
"""The run dashboard, driven without a display (offscreen Qt)."""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from ectt.core.text import message as text_for
from ectt.gui import motion
from ectt.gui.results import FinishedTest, RunOutcome
from ectt.gui.runview import FEED_LIMIT, RunView
from ectt.gui.treemodel import Tree
from ectt.rep.tree import OUTCOMES, Node


@pytest.fixture(scope="module")
def app() -> QApplication:
    return QApplication.instance() or QApplication(sys.argv[:1])  # type: ignore[return-value]


def _result(name: str, outcome: str = "pass") -> FinishedTest:
    return FinishedTest("host", "src/a.c", name, outcome)


def _counts(**values: int) -> dict[str, int]:
    return dict.fromkeys(OUTCOMES, 0) | {("pass" if k == "passed" else k): v for k, v in values.items()}


def _tree(root: str = "p", **counts: int) -> Tree:
    node = Node("p", "project", "p", counts=_counts(**counts))
    return Tree(root=root, analysis="", node=node, problems=(), output=Path("."))


def _shown(view: RunView) -> dict[str, str]:
    return {outcome: label.text() for outcome, label in view.tiles.items()}


def test_a_run_updates_counters_ring_and_feed_newest_first(app: QApplication) -> None:
    view = RunView()
    view.begin(4)
    assert view.running
    assert view.run_button.text() == text_for("gui.tree.cancel")
    assert not view.problems_button.isEnabled()
    view.progress(0, 4, "t1")
    assert view.now_line.text() == text_for("gui.run.now", test="t1")
    view.add_result(_result("t1"))
    view.add_result(_result("t2", "fail"))
    view.add_result(_result("t3", "timeout"))
    assert _shown(view) == {"pass": "1", "fail": "1", "error": "0", "timeout": "1", "not_run": "1"}
    assert view.ring.number == "33%"
    assert view.ring.value == pytest.approx(100 / 3)  # reduced motion: there at once
    assert view.tiles["error"].property("tone") == "muted"
    assert view.tiles["fail"].property("tone") == "fail"
    assert not view.problems_button.isEnabled()  # not before the run has ended
    rows = [view.feed_model.index(i).data() for i in range(view.feed_model.rowCount())]
    assert rows == ["TIMEOUT  t3  src/a.c", "FAIL  t2  src/a.c", "PASS  t1  src/a.c"]


def test_the_number_is_never_rounded_up_to_100(app: QApplication) -> None:
    view = RunView()
    view.finish(RunOutcome(_counts(passed=999, fail=1), 1000, 1.0))
    assert view.ring.number == "99%"
    assert view.ring.accessibleName() == text_for("gui.run.pass_rate_spoken", percent=99)
    view.show_tree(None)
    assert view.ring.number == "-"
    assert view.ring.accessibleName() == text_for("gui.run.pass_rate_none")


def test_with_motion_the_ring_ends_at_the_value(app: QApplication, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(motion, "reduced", lambda: False)
    view = RunView()
    view.show()
    view.begin(2)
    view.add_result(_result("a"))
    view.add_result(_result("b", "fail"))
    assert view.ring.number == "50%"
    assert view.ring.value != pytest.approx(50)
    QTest.qWait(700)
    assert view.ring.value == pytest.approx(50)


@pytest.mark.parametrize("animated", [True, False])
def test_ten_thousand_results_stay_fast_and_keep_200_rows(
    app: QApplication, monkeypatch: pytest.MonkeyPatch, animated: bool
) -> None:
    if animated:
        monkeypatch.setattr(motion, "reduced", lambda: False)
    view = RunView()
    view.show()
    view.begin(10_000)
    began = time.perf_counter()
    for i in range(10_000):
        view.add_result(_result(f"t{i}"))
    app.processEvents()
    assert time.perf_counter() - began < 10  # about 1 s here; far more only when each result costs more than the last
    assert view.feed_model.rowCount() == FEED_LIMIT
    assert view.feed_model.index(0).data(Qt.ItemDataRole.UserRole).test == "t9999"
    assert view.tiles["pass"].text() == "10000"


def test_a_click_and_enter_choose_the_right_test(app: QApplication) -> None:
    view = RunView()
    view.resize(800, 600)
    view.show()
    view.begin(2)
    view.add_result(_result("older"))
    view.add_result(_result("newer"))
    app.processEvents()
    chosen: list[FinishedTest] = []
    view.result_chosen.connect(chosen.append)
    second = view.feed.visualRect(view.feed_model.index(1))
    QTest.mouseClick(view.feed.viewport(), Qt.MouseButton.LeftButton, pos=second.center())
    view.feed.setCurrentIndex(view.feed_model.index(0))
    QTest.keyClick(view.feed, Qt.Key.Key_Return)
    assert chosen == [_result("older"), _result("newer")]


def test_cancel_then_finish_shows_cancelled_and_not_all_done(app: QApplication) -> None:
    view = RunView()
    view.begin(3)
    view.add_result(_result("a"))
    view.cancelling()
    assert not view.run_button.isEnabled()
    view.progress(3, 3, "")  # the unit is marked over
    assert view.bar.value() < view.bar.maximum()
    view.finish(RunOutcome(_counts(passed=1), 3, 2.5, cancelled=True))
    assert not view.running
    assert view.ring.accessibleDescription() == text_for("gui.run.phase.cancelled")
    assert view.count_line.text() == text_for("gui.run.done_of", done=1, total=3)
    assert view.bar.value() == 1
    assert view.elapsed.text() == text_for("gui.unit.seconds", seconds="2.5")
    assert view.run_button.text() == text_for("gui.run.again")


def test_unrun_units_do_not_read_as_everything_passed(app: QApplication) -> None:
    view = RunView()
    view.begin(5)
    view.finish(RunOutcome(_counts(passed=2), 5, 1.0, unrun=("src/b.c",)))
    assert view.tiles["not_run"].text() == "3"
    assert view.ring.number == "40%"  # tests that could not be built did not pass
    assert view.count_line.text() == text_for("gui.run.done_of", done=2, total=5)
    assert view.bar.value() < view.bar.maximum()


def test_a_run_stays_until_something_else_is_loaded(app: QApplication) -> None:
    view = RunView()
    view.show_tree(_tree(passed=1, not_run=1))
    assert view.ring.accessibleDescription() == text_for("gui.run.phase.last")
    assert view.ring.number == "100%"
    view.begin(2)
    view.add_result(_result("a", "fail"))
    before = _shown(view)
    assert not view.problems_button.isEnabled()  # Results still holds the run before
    view.show_tree(None)
    view.show_tree(_tree(passed=7))  # the run loads the tree, and then ends
    assert _shown(view) == before and view.running
    view.finish(RunOutcome(_counts(fail=1), 2, 1.0))
    assert view.problems_button.isEnabled()
    view.show_tree(_tree(passed=7))
    assert view.tiles["fail"].text() == "1"  # loading the same again keeps the run's own figures
    view.show_tree(_tree(passed=6, fail=90))
    assert view.tiles["fail"].text() == "90"
    view.show_tree(_tree("other", not_run=4))
    assert view.tiles["not_run"].text() == "4"
    assert view.ring.number == "-"
    assert view.ring.accessibleDescription() == text_for("gui.run.phase.idle")
    assert view.feed_model.rowCount() == 0


def test_the_run_button_asks_to_run_or_to_cancel(app: QApplication) -> None:
    view = RunView()
    asked: list[str] = []
    view.run_requested.connect(lambda: asked.append("run"))
    view.cancel_requested.connect(lambda: asked.append("cancel"))
    view.run_button.click()
    view.begin(1)
    view.run_button.click()
    view.finish(RunOutcome(_counts(passed=1), 1, 0.1))
    view.set_can_run(False)
    view.run_button.click()
    assert asked == ["run", "cancel"]


def test_a_unit_that_stops_part_way_does_not_read_as_everything_passed(app: QApplication) -> None:
    view = RunView()
    view.begin(2)
    view.finish(RunOutcome(_counts(passed=1), 2, 1.0))
    assert view.ring.number == "50%" and view.tiles["not_run"].text() == "1"

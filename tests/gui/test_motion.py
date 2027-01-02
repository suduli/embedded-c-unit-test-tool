# verifies: TOOL-UIX-370
"""Motion helpers: the end state is always reached, and a request for less motion skips only the movement."""

from __future__ import annotations

import pytest

pytest.importorskip("PySide6")

from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QProgressBar

from ectt.gui import commandline, motion, theme


@pytest.fixture(scope="module")
def app() -> QApplication:
    return QApplication.instance() or QApplication([])  # type: ignore[return-value]


@pytest.fixture
def moving(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(motion, "reduced", lambda: False)


def test_with_reduced_motion_the_end_state_is_there_at_once(app: QApplication) -> None:
    bar, done = QProgressBar(), []
    assert motion.reduced()
    assert motion.animate(bar, b"value", 70, 200, done=lambda: done.append(1)) is None
    assert bar.value() == 70 and done == [1]
    assert motion.fade(bar, False, 200) is None and bar.isHidden()


def test_an_animation_takes_its_time_and_ends_at_the_value(app: QApplication, moving: None) -> None:
    bar, done = QProgressBar(), []
    animation = motion.animate(bar, b"value", 80, theme.MOTION["fast"], done=lambda: done.append(1))
    assert animation is not None and animation.duration() == theme.MOTION["fast"]
    assert bar.value() < 80 and not done
    QTest.qWait(theme.MOTION["fast"] + 100)
    assert bar.value() == 80 and done == [1]


def test_a_newer_value_replaces_the_animation_that_is_running(app: QApplication, moving: None) -> None:
    bar = QProgressBar()
    motion.animate(bar, b"value", 90, 100)
    motion.animate(bar, b"value", 10, 100)
    QTest.qWait(250)
    assert bar.value() == 10


def test_a_fade_leaves_no_effect_behind(app: QApplication, moving: None) -> None:
    bar = QProgressBar()
    motion.fade(bar, True, 50)
    assert bar.graphicsEffect() is not None
    QTest.qWait(150)
    assert bar.graphicsEffect() is None and not bar.isHidden()
    motion.fade(bar, False, 50)
    QTest.qWait(150)
    assert bar.isHidden()
    bar.close()


def test_each_source_can_ask_for_less_motion(app: QApplication, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ECTT_REDUCE_MOTION")
    monkeypatch.setattr(motion, "_system_animates", lambda: True)
    assert not motion.reduced()
    motion.set_reduced(True)
    assert motion.reduced()
    motion.set_reduced(False)
    assert not motion.reduced()
    monkeypatch.setenv("ECTT_REDUCE_MOTION", "1")
    assert motion.reduced()
    monkeypatch.delenv("ECTT_REDUCE_MOTION")
    monkeypatch.setattr(motion, "_system_animates", lambda: False)
    assert motion.reduced()


@pytest.mark.parametrize(("answer", "animates"), [("false", False), ("true", True), ("", True)])
def test_the_gnome_setting_is_read_and_a_missing_tool_means_motion(
    monkeypatch: pytest.MonkeyPatch, answer: str, animates: bool
) -> None:
    motion._gnome_animates.cache_clear()
    monkeypatch.setattr(motion, "ask_system", lambda _argv: answer)
    assert motion._gnome_animates() is animates
    motion._gnome_animates.cache_clear()


def test_a_system_query_that_cannot_run_answers_nothing() -> None:
    assert commandline.ask_system(["ectt-no-such-program"]) == ""

# verifies: TOOL-UIX-090, TOOL-UIX-210, TOOL-UIX-360, TOOL-UIX-370
"""Messages in the corner and the run state: seen long enough, never in the way, and never by colour alone."""

from __future__ import annotations

import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLineEdit, QMainWindow

from ectt.gui import motion, theme
from ectt.gui.feedback import RUN_TONES, RunChip, ToastHost


@pytest.fixture
def window():  # type: ignore[no-untyped-def]
    made = QMainWindow()
    made.field = QLineEdit()
    made.setCentralWidget(made.field)
    made.statusBar()
    made.resize(900, 600)
    made.show()
    QTest.qWaitForWindowExposed(made)
    made.activateWindow()
    made.field.setFocus()
    yield made
    made.close()


def test_an_action_runs_once_and_closes_the_message(window: QMainWindow) -> None:
    host, done, said = ToastHost(window), [], []
    host.said.connect(said.append)
    toast = host.show("Title", "Text", "fail", [("Show", lambda: done.append(1))], lasting=True)
    assert said == ["Title: Text"] and toast.isVisible() and QApplication.focusWidget() is window.field
    toast.buttons[0].click()
    toast.dismiss()  # a second close is harmless
    assert done == [1] and host.toasts == []


def test_only_three_stay_and_the_oldest_goes(window: QMainWindow) -> None:
    host = ToastHost(window)
    shown = [host.show(str(number), "text") for number in range(4)]
    assert host.toasts == shown[1:]
    tops = [toast.y() for toast in host.toasts]
    assert tops == sorted(tops)  # the newest is the lowest
    host.clear()
    assert host.toasts == []


def test_escape_closes_the_message_that_has_the_focus(window: QMainWindow) -> None:
    host = ToastHost(window)
    first, second = host.show("a", "text", lasting=True), host.show("b", "text", lasting=True)
    first.buttons[-1].setFocus()
    QTest.keyClick(first.buttons[-1], Qt.Key.Key_Escape)
    assert host.toasts == [second]


def test_a_message_leaves_by_itself_but_not_while_it_is_read(window: QMainWindow, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(theme.MOTION, "toast", 60)
    host = ToastHost(window)
    failure = host.show("failure", "text", "fail", lasting=True)
    read = host.show("read", "text", "pass")
    read.buttons[-1].setFocus()
    host.show("passing", "text", "pass")
    QTest.qWait(200)
    assert host.toasts == [failure, read]
    window.field.setFocus()
    QTest.qWait(200)
    assert host.toasts == [failure]


def test_messages_stay_in_the_corner_above_the_status_bar(window: QMainWindow) -> None:
    host = ToastHost(window)
    toast = host.show("Title", "A long text that needs more than one line to be read in full. " * 2)
    for size in ((900, 600), (1200, 700)):
        window.resize(*size)
        QTest.qWait(10)
        area = toast.geometry()
        assert window.rect().contains(area) and area.bottom() < window.statusBar().y()
        assert window.width() - area.right() <= theme.SPACE_4 + 1
        assert toast.text.height() >= toast.text.heightForWidth(toast.text.width())  # nothing is cut off


@pytest.mark.parametrize("reduced", [True, False])
def test_with_or_without_motion_it_appears_and_leaves(
    window: QMainWindow, monkeypatch: pytest.MonkeyPatch, reduced: bool
) -> None:
    monkeypatch.setattr(motion, "reduced", lambda: reduced)
    host = ToastHost(window)
    toast = host.show("Title", "text", lasting=True)
    assert toast.isVisible() and (toast.graphicsEffect() is None) is reduced
    QTest.qWait(theme.MOTION["normal"] + 100)
    assert toast.graphicsEffect() is None
    toast.dismiss()
    QTest.qWait(theme.MOTION["fast"] + 100)
    assert host.toasts == []


def test_every_run_state_reads_differently(window: QMainWindow) -> None:
    chip, texts = RunChip(), set()
    for state in RUN_TONES:
        chip.set_state(state, done=3, total=48, count=2)
        assert chip.state == state and chip.text() in chip.accessibleName()
        texts.add(chip.text())
    assert len(texts) == len(RUN_TONES)
    chip.set_state("running", done=3, total=48)
    assert "3" in chip.text() and "48" in chip.text()

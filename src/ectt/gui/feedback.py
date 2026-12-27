"""What the window tells the user as things happen: messages in the corner, and the run state in the status bar.

A message about a success leaves by itself; one about a failure stays until it is dismissed (WCAG 2.1 SC 2.2.3).
Neither takes the keyboard focus from what the user is doing (TOOL-UIX-360, TOOL-UIX-370).
"""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence

from PySide6.QtCore import QEvent, QObject, Qt, QTimer, Signal
from PySide6.QtGui import QAccessible, QAccessibleEvent, QKeyEvent
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QStatusBar,
    QVBoxLayout,
    QWidget,
)

from ectt.core.text import message as text_for
from ectt.gui import motion, theme

__all__ = ["RUN_TONES", "MessageLabel", "RunChip", "Toast", "ToastHost"]

Action = tuple[str, Callable[[], object]]

_WIDTH = 8 * theme.TARGET


class MessageLabel(QLabel):
    """Wrapped text that may hold a long path. Qt breaks lines at spaces only, so a path would widen the window.

    ``text()`` gives back what was set. What is drawn has invisible break points, so do not make this one selectable.
    """

    def __init__(self, text: str = "") -> None:
        super().__init__()
        self._text = ""
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setWordWrap(True)
        self.setText(text)

    def setText(self, text: str) -> None:
        if self.accessibleName() == self._text:  # not one the panel gave
            self.setAccessibleName(text)  # a screen reader spells the path without the break points
        self._text = text
        # In a long word: after each separator, and inside a name that is itself long.
        super().setText(re.sub(r"\S{21,}", lambda word: re.sub(r"[\\/]|[^\\/]{20}", "\\g<0>\u200b", word[0]), text))

    def text(self) -> str:
        return self._text


class Toast(QFrame):
    """One message with up to two actions and a Dismiss button."""

    closed = Signal()

    def __init__(
        self, title: str, text: str, tone: str, actions: Sequence[Action] = (), *, lasting: bool = False, parent: QWidget
    ) -> None:
        super().__init__(parent)
        self.lasting = lasting
        self._leaving = False
        self.setProperty("own_spacing", True)
        self.setFixedWidth(_WIDTH)
        self.setAccessibleName(text_for("gui.toast.group", title=title))
        self.setAccessibleDescription(text)
        theme.mark(self, card="raised")
        self.title = theme.mark(QLabel(title), kind="heading", tone=tone)
        self.text = MessageLabel(text)
        for label in (self.title, self.text):
            label.setTextFormat(Qt.TextFormat.PlainText)
        row = QHBoxLayout()
        row.setSpacing(theme.SPACE_2)
        self.buttons: list[QPushButton] = []
        for number, (name, call) in enumerate(actions):
            button = QPushButton(name)
            if number == 0:
                theme.primary(button)
            button.clicked.connect(lambda _checked=False, call=call: self._act(call))
            self.buttons.append(button)
        close = QPushButton(text_for("gui.toast.close"))
        close.clicked.connect(self.dismiss)
        self.buttons.append(close)
        for button in self.buttons:
            button.setMinimumHeight(theme.TARGET)
            row.addWidget(button)
        row.addStretch(1)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(*[theme.SPACE_3] * 4)
        layout.setSpacing(theme.SPACE_2)
        layout.addWidget(self.title)
        layout.addWidget(self.text)
        layout.addLayout(row)
        self._clock = QTimer(self)
        self._clock.setSingleShot(True)
        self._clock.setInterval(theme.MOTION["toast"])
        self._clock.timeout.connect(self.dismiss)
        QApplication.instance().focusChanged.connect(self._watch)  # type: ignore[union-attr]
        self._watch()

    def _watch(self, *_: object) -> None:
        """Count down only while nobody is reading it with the pointer or the keyboard."""
        if self.lasting or self._leaving:
            return
        focused = QApplication.focusWidget()
        if self.underMouse() or (focused is not None and self.isAncestorOf(focused)):
            self._clock.stop()
        elif not self._clock.isActive():
            self._clock.start()

    def event(self, event: QEvent) -> bool:
        handled = super().event(event)
        if event.type() in (QEvent.Type.Enter, QEvent.Type.Leave):
            self._watch()
        return handled

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self.dismiss()
        else:
            super().keyPressEvent(event)

    def _act(self, call: Callable[[], object]) -> None:
        self.dismiss()
        call()

    def dismiss(self) -> None:
        if self._leaving:
            return
        self._leaving = True
        self._clock.stop()
        motion.fade(self, False, theme.MOTION["fast"], done=self._gone)

    def _gone(self) -> None:
        self.closed.emit()
        self.deleteLater()


class ToastHost(QObject):
    """Shows the messages of one window in its bottom-right corner, the newest lowest."""

    MAX = 3
    #: Every message as one line, for a history.
    said = Signal(str)

    def __init__(self, window: QWidget) -> None:
        super().__init__(window)
        self._window = window
        self.toasts: list[Toast] = []
        window.installEventFilter(self)

    def show(
        self, title: str, text: str, tone: str = "text", actions: Sequence[Action] = (), *, lasting: bool = False
    ) -> Toast:
        while len(self.toasts) >= self.MAX:
            self._drop(self.toasts[0])
        toast = Toast(title, text, tone, actions, lasting=lasting, parent=self._window)
        toast.closed.connect(lambda: self._forget(toast))
        self.toasts.append(toast)
        self._place()
        motion.fade(toast, True, theme.MOTION["normal"])
        toast.raise_()
        QAccessible.updateAccessibility(QAccessibleEvent(toast, QAccessible.Event.Alert))
        self.said.emit(f"{title}: {text}")
        return toast

    def clear(self) -> None:
        for toast in list(self.toasts):
            self._drop(toast)

    def _drop(self, toast: Toast) -> None:
        self._forget(toast)
        toast.dismiss()

    def _forget(self, toast: Toast) -> None:
        if toast in self.toasts:
            self.toasts.remove(toast)
            self._place()

    def _place(self) -> None:
        window = self._window
        bottom = window.height() - theme.SPACE_4
        status = window.findChild(QStatusBar)
        if status is not None and status.isVisible():
            bottom -= status.height()
        for toast in reversed(self.toasts):
            height = toast.heightForWidth(_WIDTH) if toast.hasHeightForWidth() else toast.sizeHint().height()
            toast.resize(_WIDTH, height)
            bottom -= height
            toast.move(window.width() - _WIDTH - theme.SPACE_4, bottom)
            bottom -= theme.SPACE_2

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if event.type() in (QEvent.Type.Resize, QEvent.Type.Show) and watched is self._window:
            self._place()
        return False


#: The colour of each run state; the words carry the meaning.
RUN_TONES = {
    "idle": "muted",
    "building": "accent",
    "running": "accent",
    "cancelling": "accent",
    "cancelled": "timeout",
    "finished": "pass",
    "failed": "fail",
    "unrun": "fail",
    "unread": "fail",
    "build_done": "pass",
    "build_tests_failed": "fail",
    "build_failed": "fail",
}


class RunChip(QLabel):
    """The run state in words, with a colour that agrees."""

    def __init__(self) -> None:
        super().__init__()
        self.state = ""
        self.set_state("idle")

    def set_state(self, state: str, **values: object) -> None:
        text = text_for(f"gui.status.{state}", **values)
        if state != self.state:
            theme.mark(self, tone=RUN_TONES[state], kind="chip")
        self.state = state
        self.setText(text)
        self.setAccessibleName(text_for("gui.status.chip", state=text))

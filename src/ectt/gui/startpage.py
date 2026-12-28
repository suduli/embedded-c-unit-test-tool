# implements: TOOL-UIX-030, TOOL-UIX-060, TOOL-UIX-070
"""The Start page: the six steps from source to report, what each has reached and which one is next.

``workflow_steps`` decides all of it from plain facts and needs no Qt objects; ``StartPage`` only draws the answer.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QHideEvent,
    QPainter,
    QPaintEvent,
    QPen,
    QResizeEvent,
    QShowEvent,
)
from PySide6.QtWidgets import (
    QFrame,
    QGraphicsOpacityEffect,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ectt.core.text import message as text_for
from ectt.gui import motion, theme
from ectt.gui.coverage import LOW_COVERAGE, percent
from ectt.rep.tree import OUTCOMES

__all__ = ["Facts", "StartPage", "Step", "workflow_steps"]

#: The least page width, in pixels, for three and for two columns of cards.
_THREE_COLUMNS, _TWO_COLUMNS = 720, 480
_STAGGER_MS = 50
_TONE = {"done": "pass", "attention": "timeout", "ready": "accent", "waiting": "muted"}


@dataclass(frozen=True)
class Facts:
    project: str = ""
    environments: int = 0
    unusable: int = 0
    units: int = 0  # units in the loaded tree
    counts: Mapping[str, int] = field(default_factory=lambda: dict.fromkeys(OUTCOMES, 0))
    covered: int = 0
    lines: int = 0
    build: str = ""  # "", "running", "done" or "failed"
    running: bool = False


@dataclass(frozen=True)
class Step:
    key: str  # "project", "scope", "build", "run", "coverage" or "report"
    state: str  # "done", "attention", "ready" or "waiting"
    detail: str
    current: bool


_Answer = tuple[str, str]  # (state, detail)


def _project(facts: Facts) -> _Answer:
    if not facts.project:
        return "ready", text_for("gui.start.project.none")
    if not facts.environments:
        return "attention", text_for("gui.start.project.no_environment", name=facts.project)
    if facts.unusable:
        return "attention", text_for("gui.start.project.unusable", count=facts.unusable)
    return "done", text_for("gui.start.project.done", name=facts.project, count=facts.environments)


def _scope(facts: Facts) -> _Answer:
    if not facts.project:
        return "waiting", text_for("gui.start.scope.waiting")
    if facts.units:
        return "done", text_for("gui.start.scope.done", count=facts.units)
    return "ready", text_for("gui.start.scope.none")


def _build(facts: Facts) -> _Answer:
    if not (facts.project and facts.environments):
        return "waiting", text_for("gui.start.build.waiting")
    state = {"failed": "attention", "tests_failed": "attention", "done": "done"}.get(facts.build, "ready")
    return state, text_for(f"gui.start.build.{facts.build or 'ready'}")


def _failed(facts: Facts) -> int:
    return sum(facts.counts.get(name, 0) for name in ("fail", "error", "timeout"))


def _has_results(facts: Facts) -> bool:
    return bool(_failed(facts) + facts.counts.get("pass", 0))


def _run(facts: Facts) -> _Answer:
    if facts.running:
        return "ready", text_for("gui.start.run.running")
    if not facts.units or not sum(facts.counts.values()):
        return "waiting", text_for("gui.start.run.waiting")
    if failed := _failed(facts):
        return "attention", text_for("gui.start.run.failed", count=failed)
    if not_run := facts.counts.get("not_run", 0):
        return "ready", text_for("gui.start.run.ready", count=not_run)
    return "done", text_for("gui.start.run.done", count=facts.counts.get("pass", 0))


def _coverage(facts: Facts) -> _Answer:
    if not facts.lines:
        return "waiting", text_for("gui.start.coverage.waiting")
    figure = percent(facts.covered, facts.lines)
    if 100 * facts.covered < LOW_COVERAGE * facts.lines:
        return "attention", text_for("gui.start.coverage.low", percent=figure, limit=LOW_COVERAGE)
    return "done", text_for("gui.start.coverage.done", percent=figure)


def _report(facts: Facts) -> _Answer:
    if _has_results(facts) or facts.lines:
        return "ready", text_for("gui.start.report.ready")
    return "waiting", text_for("gui.start.report.waiting")


def _current(states: Mapping[str, str], facts: Facts) -> str:
    optional = {"scope", "report"}
    if _has_results(facts) or facts.running:
        optional.add("build")
    for key, state in states.items():
        if state == "attention":
            return key
    for key, state in states.items():
        if state == "ready" and key not in optional:
            return key
    # A tree with no tests leaves nothing to do and no report to open: point at Run, not at a waiting Report.
    return "report" if states["report"] == "ready" else "run"


def workflow_steps(facts: Facts) -> list[Step]:
    """The six steps in order; exactly one of them is current."""
    answers = {
        "project": _project(facts),
        "scope": _scope(facts),
        "build": _build(facts),
        "run": _run(facts),
        "coverage": _coverage(facts),
        "report": _report(facts),
    }
    current = _current({key: state for key, (state, _detail) in answers.items()}, facts)
    return [Step(key, state, detail, key == current) for key, (state, detail) in answers.items()]


class _Mark(QWidget):
    """A round sign beside a step's state: tick, exclamation mark, dots or the step number."""

    def __init__(self, number: int, parent: QWidget) -> None:
        super().__init__(parent)
        self._number = number
        self.state = "waiting"
        self.setFixedSize(2 * theme.SPACE_4, 2 * theme.SPACE_4)

    def paintEvent(self, event: QPaintEvent) -> None:
        colour = QColor(getattr(theme.current(), theme.TONES[_TONE[self.state]]))
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        pen = QPen(colour, 2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        side = float(self.width())
        painter.drawEllipse(QRectF(1, 1, side - 2, side - 2))
        if self.state == "done":
            points = [QPointF(side * x, side * y) for x, y in ((0.30, 0.52), (0.44, 0.66), (0.70, 0.37))]
            painter.drawPolyline(points)
        elif self.state == "attention":
            painter.drawLine(QPointF(side / 2, side * 0.28), QPointF(side / 2, side * 0.56))
            painter.drawPoint(QPointF(side / 2, side * 0.72))
        elif self.state == "waiting":
            pen.setWidth(4)
            painter.setPen(pen)
            for x in (0.30, 0.50, 0.70):
                painter.drawPoint(QPointF(side * x, side / 2))
        else:
            font = painter.font()
            font.setBold(True)
            painter.setFont(font)
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, str(self._number))


def _label(parent: QWidget, text: str = "", **properties: Any) -> QLabel:
    label = QLabel(text, parent)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setWordWrap(True)
    label.setMinimumWidth(1)  # a long name without spaces must not widen the page
    return theme.mark(label, **properties) if properties else label


class _Card(QFrame):
    """One step. ``state`` and ``detail`` are the plain strings it shows."""

    def __init__(self, key: str, number: int, parent: QWidget) -> None:
        super().__init__(parent)
        self.state = ""
        self.detail = ""
        self.current = False
        self.setProperty("own_spacing", True)
        theme.mark(self, card=True)
        name = text_for(f"gui.start.{key}")

        self._mark = _Mark(number, self)
        eyebrow = _label(self, text_for("gui.start.step", number=number).upper(), kind="eyebrow")
        self._word = _label(self)
        self._detail = _label(self)
        self.button = QPushButton(text_for("gui.start.open", step=name), self)
        self.button.setMinimumHeight(theme.TARGET)

        titles = QVBoxLayout()
        titles.setSpacing(0)
        titles.addWidget(eyebrow)
        titles.addWidget(_label(self, name, kind="heading"))
        top = QHBoxLayout()
        top.setSpacing(theme.SPACE_3)
        top.addWidget(self._mark, 0, Qt.AlignmentFlag.AlignTop)
        top.addLayout(titles, 1)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(*[theme.SPACE_4] * 4)
        layout.setSpacing(theme.SPACE_2)
        layout.addLayout(top)
        layout.addSpacing(theme.SPACE_1)
        layout.addWidget(self._word)
        layout.addWidget(self._detail)
        layout.addStretch(1)
        layout.addSpacing(theme.SPACE_1)
        layout.addWidget(self.button)

        policy = self.sizePolicy()
        policy.setVerticalPolicy(QSizePolicy.Policy.Preferred)
        self.setSizePolicy(policy)

    def show_step(self, step: Step) -> None:
        if step.detail != self.detail:
            self.detail = step.detail
            self._detail.setText(step.detail)
        if step.state != self.state:
            self.state = self._mark.state = step.state
            word = text_for(f"gui.start.state.{step.state}")
            self._word.setText(word)
            theme.mark(self._word, tone=_TONE[step.state])
            self._mark.setAccessibleName(word)
            self._mark.update()
        if step.current != self.current:
            self.current = step.current
            theme.mark(self, active=step.current)
            theme.mark(self.button, primary=step.current)


class StartPage(QWidget):
    """The six step cards under the project's name; ``step_chosen`` carries the key of the button pressed."""

    step_chosen = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setProperty("own_spacing", True)
        self._columns = 0
        self._entered = False

        body = QWidget()
        body.setProperty("own_spacing", True)
        self.title = _label(body, kind="title")
        lead = _label(body, text_for("gui.start.lead"), tone="muted")

        self.cards: dict[str, _Card] = {}
        self._timers: list[QTimer] = []
        for index, step in enumerate(workflow_steps(Facts())):
            card = _Card(step.key, index + 1, body)
            card.button.clicked.connect(lambda _checked=False, key=step.key: self.step_chosen.emit(key))
            self.cards[step.key] = card
            timer = QTimer(self)
            timer.setSingleShot(True)
            timer.setInterval(index * _STAGGER_MS)
            timer.timeout.connect(lambda card=card: motion.fade(card, True, theme.MOTION["normal"]))
            self._timers.append(timer)

        self._grid = QGridLayout()
        self._grid.setSpacing(theme.SPACE_3)
        column = QVBoxLayout(body)
        column.setContentsMargins(*[theme.SPACE_4] * 4)
        column.setSpacing(theme.SPACE_1)
        column.addWidget(self.title)
        column.addWidget(lead)
        column.addSpacing(theme.SPACE_3)
        column.addLayout(self._grid)
        column.addStretch(1)

        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(body)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll)

        self._arrange(3)
        self.show_facts(Facts())

    def show_facts(self, facts: Facts) -> None:
        name = facts.project or text_for("gui.start.none")
        if name != self.title.text():
            self.title.setText(name)
        for step in workflow_steps(facts):
            self.cards[step.key].show_step(step)

    def _arrange(self, columns: int) -> None:
        if columns == self._columns:
            return
        self._columns = columns
        for index, card in enumerate(self.cards.values()):
            self._grid.removeWidget(card)
            self._grid.addWidget(card, index // columns, index % columns)
        for column in range(3):
            self._grid.setColumnStretch(column, 1 if column < columns else 0)

    def resizeEvent(self, event: QResizeEvent) -> None:
        width = event.size().width()
        self._arrange(3 if width >= _THREE_COLUMNS else 2 if width >= _TWO_COLUMNS else 1)
        super().resizeEvent(event)

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        if self._entered:
            return
        self._entered = True
        if motion.reduced():
            return
        # Transparent, not hidden: a hidden card gives up its cell and the grid would jump.
        for card, timer in zip(self.cards.values(), self._timers, strict=True):
            effect = QGraphicsOpacityEffect(card)
            effect.setOpacity(0.0)
            card.setGraphicsEffect(effect)
            timer.start()

    def hideEvent(self, event: QHideEvent) -> None:
        for card, timer in zip(self.cards.values(), self._timers, strict=True):
            timer.stop()
            card.setGraphicsEffect(None)  # type: ignore[arg-type]
        super().hideEvent(event)

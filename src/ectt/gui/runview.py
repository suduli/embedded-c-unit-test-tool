"""Mission Control: the run dashboard with the pass ring, the outcome counters and the live feed.

It only shows what it is told (TOOL-UIX-120, TOOL-UIX-210, TOOL-UIX-220): the window starts and cancels runs and
hands over progress, finished tests and the outcome.
"""

from __future__ import annotations

import math
import time
from collections.abc import Mapping

from PySide6.QtCore import (
    Property,
    QAbstractListModel,
    QModelIndex,
    QPersistentModelIndex,
    QRect,
    QRectF,
    QSize,
    Qt,
    QTimer,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
    QKeyEvent,
    QPainter,
    QPaintEvent,
    QPen,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListView,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStackedLayout,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QVBoxLayout,
    QWidget,
)

from ectt.core.text import message as text_for
from ectt.gui import motion, settings, theme
from ectt.gui.results import FinishedTest, RunOutcome
from ectt.gui.treemodel import Tree
from ectt.rep.tree import OUTCOMES

__all__ = ["FEED_LIMIT", "ElidedLabel", "FeedModel", "PassRing", "RunView"]

#: The most finished tests the live feed keeps.
FEED_LIMIT = 200

_RING, _STROKE = 180, 10
_CAP_GAP = 10.0  # degrees left open below 100 percent, so the round caps never close the ring
_PROBLEMS = ("fail", "error", "timeout")
_TILES = {
    "pass": "gui.run.passed",
    "fail": "gui.run.failed",
    "error": "gui.run.error",
    "timeout": "gui.run.timeout",
    "not_run": "gui.run.not_run",
}
_Index = QModelIndex | QPersistentModelIndex


def _rate(counts: Mapping[str, int]) -> float | None:
    """Percent passed of the tests that have an outcome; None when none has."""
    ran = sum(n for outcome, n in counts.items() if outcome != "not_run")
    return 100 * counts.get("pass", 0) / ran if ran else None


class PassRing(QWidget):
    """The painted pass rate. The arc moves; the number is always the true one."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._rate: float | None = None
        self._value = 0.0
        self._phase = ""
        #: No movement, already decided: asking motion.reduced() for every result of a run is too slow.
        self.still = False
        self.setFixedSize(_RING, _RING)
        # Many results in one turn of the event loop start one animation, not thousands.
        self._later = QTimer(self)
        self._later.setSingleShot(True)
        self._later.timeout.connect(self._move)
        self.set_rate(None)

    def _get_value(self) -> float:
        return self._value

    def _set_value(self, value: float) -> None:
        self._value = value
        self.update()

    value = Property(float, _get_value, _set_value)

    @property
    def number(self) -> str:
        """What the centre says: whole percent rounded down, so 99.9 is not 100."""
        return "-" if self._rate is None else f"{math.floor(self._rate)}%"

    def set_rate(self, rate: float | None) -> None:
        self._rate = rate
        self.setAccessibleName(
            text_for("gui.run.pass_rate_none")
            if rate is None
            else text_for("gui.run.pass_rate_spoken", percent=math.floor(rate))
        )
        self.update()
        if self.still:
            self._set_value(rate or 0.0)
            return
        if self._later.isActive():
            return
        if not self.isVisible() or motion.reduced():
            self._move()
        else:
            self._later.start()

    def set_phase(self, text: str) -> None:
        self._phase = text
        self.setAccessibleDescription(text)
        self.update()

    def _move(self) -> None:
        ms = theme.MOTION["emphasis"] if self.isVisible() else 0
        motion.animate(self, b"value", self._rate or 0.0, ms, self._value)

    def paintEvent(self, event: QPaintEvent) -> None:
        palette = theme.current()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        half = _STROKE / 2
        ring = QRectF(self.rect()).adjusted(half, half, -half, -half)
        pen = QPen(QColor(palette.divider), _STROKE)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        painter.drawEllipse(ring)
        if self._value > 0:
            span = 360 * self._value / 100
            if self._value < 100:
                span = min(span, 360 - _CAP_GAP)
            pen.setColor(QColor(palette.pass_))
            painter.setPen(pen)
            painter.drawArc(ring, 90 * 16, -round(span * 16))
        eyebrow = QFont(self.font())
        eyebrow.setPointSizeF(8)
        eyebrow.setWeight(QFont.Weight.DemiBold)
        phase = QFont(self.font())
        phase.setPointSizeF(9)
        lines = (
            (self.number, theme.mono_font(24), palette.text),
            (text_for("gui.run.pass_rate"), eyebrow, palette.muted),
            (self._phase, phase, palette.text),
        )
        heights = [QFontMetrics(font).height() for _text, font, _colour in lines]
        top = (self.height() - sum(heights)) // 2
        for (text, font, colour), height in zip(lines, heights, strict=True):
            painter.setFont(font)
            painter.setPen(QColor(colour))
            painter.drawText(QRect(0, top, self.width(), height), Qt.AlignmentFlag.AlignCenter, text)
            top += height


class FeedModel(QAbstractListModel):
    """The newest finished tests, newest first. Each row remembers its arrival number for the flash."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._rows: list[tuple[int, FinishedTest]] = []
        self.arrived = 0

    def rowCount(self, parent: _Index = QModelIndex()) -> int:  # noqa: B008 - Qt's name and signature
        return 0 if parent.isValid() else len(self._rows)

    def data(self, index: _Index, role: int = Qt.ItemDataRole.DisplayRole) -> object:
        if not index.isValid():
            return None
        arrival, result = self._rows[index.row()]
        if role in (Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.ToolTipRole):
            return f"{_word(result.outcome)}  {result.test}  {result.unit}"
        if role == Qt.ItemDataRole.UserRole:
            return result
        if role == Qt.ItemDataRole.UserRole + 1:
            return arrival
        return None

    def add(self, result: FinishedTest) -> None:
        self.arrived += 1
        self.beginInsertRows(QModelIndex(), 0, 0)
        self._rows.insert(0, (self.arrived, result))
        self.endInsertRows()
        if len(self._rows) > FEED_LIMIT:
            self.beginRemoveRows(QModelIndex(), FEED_LIMIT, len(self._rows) - 1)
            del self._rows[FEED_LIMIT:]
            self.endRemoveRows()

    def clear(self) -> None:
        self.beginResetModel()
        self._rows.clear()
        self.endResetModel()


def _word(outcome: str) -> str:
    return text_for(f"gui.outcome.{outcome}") if outcome in OUTCOMES else outcome


class _FeedDelegate(QStyledItemDelegate):
    """Outcome word, test name, and the unit at the right; a new row starts in the selection colour."""

    changed = Signal()

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self._strength = 0.0
        self.since = 0  # rows that arrived from this number on are flashing

    def _get_strength(self) -> float:
        return self._strength

    def _set_strength(self, value: float) -> None:
        self._strength = value
        self.changed.emit()

    def flashing(self) -> bool:
        return self._strength > 0

    #: How strongly new rows are tinted: 1 falling to 0. A Qt property, so the animation needs no Python callback.
    strength = Property(float, _get_strength, _set_strength)

    def sizeHint(self, option: QStyleOptionViewItem, index: _Index) -> QSize:
        height = QFontMetrics(theme.mono_font()).height() + 2 * theme.SPACE_2
        return QSize(0, height)

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index: _Index) -> None:
        styled = QStyleOptionViewItem(option)
        self.initStyleOption(styled, index)
        styled.text = ""  # type: ignore[attr-defined]
        widget = styled.widget  # type: ignore[attr-defined]
        widget.style().drawControl(QStyle.ControlElement.CE_ItemViewItem, styled, painter, widget)
        result = index.data(Qt.ItemDataRole.UserRole)
        palette = theme.current()
        row: QRect = option.rect  # type: ignore[attr-defined]
        painter.save()
        selected = bool(option.state & QStyle.StateFlag.State_Selected)  # type: ignore[attr-defined]
        if self._strength > 0 and index.data(Qt.ItemDataRole.UserRole + 1) >= self.since:
            tint = QColor(palette.selection)
            tint.setAlphaF(self._strength)
            painter.fillRect(row, tint)
        font = theme.mono_font()
        painter.setFont(font)
        metrics = QFontMetrics(font)
        area = row.adjusted(theme.SPACE_2, 0, -theme.SPACE_2, 0)
        word = max(metrics.horizontalAdvance(_word(outcome)) for outcome in OUTCOMES) + theme.SPACE_3
        unit = min(metrics.horizontalAdvance(result.unit), area.width() // 3)
        name = max(area.width() - word - unit - theme.SPACE_3, 0)
        columns = (
            (area.left(), word, _word(result.outcome), theme.outcome_colour(result.outcome) or palette.muted),
            (area.left() + word, name, result.test, palette.text),
            (area.right() + 1 - unit, unit, result.unit, palette.muted),
        )
        for left, width, text, colour in columns:
            # Only the body text colour is checked for contrast on the selection; the word still says the outcome.
            painter.setPen(QColor(palette.text if selected else colour))
            painter.drawText(
                QRect(left, area.top(), width, area.height()),
                Qt.AlignmentFlag.AlignVCenter,
                metrics.elidedText(text, Qt.TextElideMode.ElideRight, width),
            )
        painter.restore()


class _FeedView(QListView):
    """Enter chooses a row the way a click does, on every platform."""

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and self.currentIndex().isValid():
            self.clicked.emit(self.currentIndex())
            event.accept()
            return
        super().keyPressEvent(event)


class ElidedLabel(QLabel):
    """One line that is cut with an ellipsis; ``text()`` stays whole, and it keeps its height when empty."""

    def __init__(self) -> None:
        super().__init__()
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)

    def sizeHint(self) -> QSize:
        return QSize(0, self.fontMetrics().height())

    def minimumSizeHint(self) -> QSize:
        return self.sizeHint()

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        heading = self.property("kind") == "heading"
        painter.setPen(QColor(theme.current().text if heading else theme.current().muted))
        text = self.fontMetrics().elidedText(self.text(), Qt.TextElideMode.ElideRight, self.width())
        painter.drawText(self.rect(), Qt.AlignmentFlag.AlignVCenter, text)


def _label(text: str = "", **properties: object) -> QLabel:
    label = QLabel(text)
    label.setTextFormat(Qt.TextFormat.PlainText)
    theme.mark(label, **properties)
    return label


def _own(widget: QWidget) -> QWidget:
    widget.setProperty("own_spacing", True)
    return widget


class RunView(QWidget):
    """The dashboard of one run: ring, counters, progress and the live feed."""

    run_requested = Signal()
    cancel_requested = Signal()
    problems_requested = Signal()
    result_chosen = Signal(object)  # a FinishedTest

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        _own(self)
        self.setAccessibleName(text_for("gui.run.view"))
        self._counts = dict.fromkeys(OUTCOMES, 0)
        self._done = self._total = self._finished_tests = 0
        self._running = self._cancelling = False
        self._can_run = True
        self._ran = False  # a run has ended, so the button offers another
        self._kept: Tree | None = None  # what the run loaded as it ended: its own numbers stay until this changes
        self._root: str | None = None
        self._started = 0.0
        self._clock = QTimer(self)
        self._clock.setInterval(500)
        self._clock.timeout.connect(self._tick)

        body = _own(QWidget())
        column = QVBoxLayout(body)
        column.setContentsMargins(*[theme.SPACE_2] * 4)
        column.setSpacing(theme.SPACE_2)
        column.addWidget(self._build_dashboard())
        column.addWidget(self._build_feed(), 1)
        column.addWidget(self._build_triage())

        scroll = QScrollArea()
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidgetResizable(True)
        scroll.setWidget(body)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll)
        self._idle()

    # -- building -----------------------------------------------------------------------------------------------------

    def _build_dashboard(self) -> QFrame:
        self.card = QFrame()
        _own(self.card)
        theme.mark(self.card, card=True, active=False)
        self.ring = PassRing()

        tiles = QHBoxLayout()
        tiles.setSpacing(theme.SPACE_2)
        self.tiles: dict[str, QLabel] = {}
        for outcome, key in _TILES.items():
            tile = QVBoxLayout()
            tile.setSpacing(0)
            tile.addWidget(_label(text_for(key), kind="eyebrow"))
            number = _label("0", kind="figure", tone="muted")
            tile.addWidget(number)
            self.tiles[outcome] = number
            tiles.addLayout(tile, 1)

        counted = QHBoxLayout()
        counted.setSpacing(theme.SPACE_2)
        self.count_line = _label(tone="muted")
        self.elapsed = _label(tone="muted", mono=True)
        counted.addWidget(self.count_line)
        counted.addStretch(1)
        counted.addWidget(self.elapsed)

        self.bar = QProgressBar()
        theme.mark(self.bar, thin=True)
        self.bar.setTextVisible(False)
        self.bar.setAccessibleName(text_for("gui.run.progress"))
        self.now_line = ElidedLabel()

        buttons = QHBoxLayout()
        buttons.setSpacing(theme.SPACE_2)
        self.run_button = theme.primary(QPushButton(text_for("gui.run.start")))
        self.run_button.clicked.connect(self._run_clicked)
        self.problems_button = QPushButton(text_for("gui.run.problems"))
        self.problems_button.setMinimumHeight(theme.TARGET)
        self.problems_button.clicked.connect(self.problems_requested)
        buttons.addWidget(self.run_button)
        buttons.addWidget(self.problems_button)
        buttons.addStretch(1)

        right = QVBoxLayout()
        right.setSpacing(theme.SPACE_2)
        right.addStretch(1)
        right.addLayout(tiles)
        right.addLayout(counted)
        right.addWidget(self.bar)
        right.addWidget(self.now_line)
        right.addLayout(buttons)
        right.addStretch(1)

        row = QHBoxLayout(self.card)
        row.setContentsMargins(*[theme.SPACE_3] * 4)
        row.setSpacing(theme.SPACE_4)
        row.addWidget(self.ring)
        row.addLayout(right, 1)
        return self.card

    def _build_feed(self) -> QFrame:
        card = QFrame()
        _own(card)
        theme.mark(card, card=True)
        self.feed_model = FeedModel(self)
        self.feed = _FeedView()
        self.feed.setModel(self.feed_model)
        self._delegate = _FeedDelegate(self.feed)
        self.feed.setItemDelegate(self._delegate)
        self._delegate.changed.connect(self.feed.viewport().update)
        self.feed.setUniformItemSizes(True)
        self.feed.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.feed.setAccessibleName(text_for("gui.run.feed_label"))
        self.feed.clicked.connect(self._choose)
        self._empty = _label(text_for("gui.run.feed_empty"), tone="muted")
        self._empty.setWordWrap(True)
        self._empty.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self._pages = QStackedLayout()
        self._pages.addWidget(self._empty)
        self._pages.addWidget(self.feed)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(*[theme.SPACE_3] * 4)
        layout.setSpacing(theme.SPACE_2)
        layout.addWidget(_label(text_for("gui.run.feed"), kind="eyebrow"))
        layout.addLayout(self._pages, 1)
        card.setMinimumHeight(3 * theme.TARGET)
        return card

    def _build_triage(self) -> QFrame:
        self.triage = QFrame()
        _own(self.triage)
        theme.mark(self.triage, card=True)
        layout = QVBoxLayout(self.triage)
        layout.setContentsMargins(*[theme.SPACE_3] * 4)
        layout.addWidget(_label(text_for("gui.run.triage"), kind="eyebrow"))
        self.triage.setVisible(settings.flag("ai_triage"))
        return self.triage

    # -- what the window calls ----------------------------------------------------------------------------------------

    @property
    def running(self) -> bool:
        return self._running

    def set_can_run(self, on: bool) -> None:
        self._can_run = on
        self._buttons()

    def show_tree(self, tree: Tree | None) -> None:
        """Show what the project stored. A run stays on screen until something else than its own end is loaded."""
        if self._running:
            self._kept = tree  # a run loads the tree again just before it ends
            return
        root = None if tree is None else tree.root
        same = root is not None and self._root in (None, root)
        if tree is not None and same and tree == self._kept:
            self._root = root
            return
        if not same:
            self.feed_model.clear()
            self._pages.setCurrentWidget(self._empty)
            self._ran = False
        self._root, self._kept = root, None
        if tree is None:
            self._idle()
            return
        counts = tree.node.counts
        total = sum(counts.values())
        self._show(counts, total - counts["not_run"], total)
        self.elapsed.setText("")
        self._phase("last" if _rate(counts) is not None else "idle")

    def begin(self, total: int) -> None:
        self._running, self._cancelling, self._kept = True, False, None
        self._finished_tests = 0
        self.ring.still = motion.reduced()
        self.feed_model.clear()
        self._empty.setText(text_for("gui.run.feed_waiting"))
        self._pages.setCurrentWidget(self._empty)
        self._show(dict.fromkeys(OUTCOMES, 0) | {"not_run": total}, 0, total)
        self.now_line.setText("")
        self._started = time.monotonic()
        self._seconds(0.0)
        self._clock.start()
        theme.mark(self.card, active=True)
        self._phase("building")

    def progress(self, done: int, total: int, now: str, *, building: bool = False) -> None:
        if not self._running:
            return
        self._total = total
        if not self._cancelling:  # a cancelled unit is marked over, though its tests never ran
            self._done = done
            self._phase("building" if building else "running")
        self.now_line.setText(text_for("gui.run.now", test=now) if now else "")
        self._counts["not_run"] = max(total - self._finished_tests, 0)
        self._show(self._counts, self._done, total)

    def add_result(self, result: FinishedTest) -> None:
        if not self._running:
            return
        self._finished_tests += 1
        if result.outcome in self._counts and result.outcome != "not_run":
            self._counts[result.outcome] += 1
        self._counts["not_run"] = max(self._total - self._finished_tests, 0)
        self.feed_model.add(result)
        self._pages.setCurrentWidget(self.feed)
        self._flash()
        if not self._cancelling:
            self._phase("running")
        self._show(self._counts, max(self._done, self._finished_tests), self._total)

    def cancelling(self) -> None:
        if not self._running:
            return
        self._cancelling = True
        self._phase("cancelling")
        self._buttons()

    def finish(self, outcome: RunOutcome) -> None:
        self._clock.stop()
        self._running = self._cancelling = self.ring.still = False
        self._ran = True
        theme.mark(self.card, active=False)
        self._empty.setText(text_for("gui.run.feed_empty"))
        counts = {name: outcome.counts.get(name, 0) for name in OUTCOMES} | {"not_run": outcome.not_run}
        self.now_line.setText("")
        self._seconds(outcome.seconds)
        self._phase("cancelled" if outcome.cancelled else "finished")
        self._show(counts, outcome.total - outcome.not_run, outcome.total)
        if outcome.not_run and not outcome.cancelled:
            # Planned tests that never ran did not pass, so what did run must not read as 100 percent.
            self.ring.set_rate(100 * counts["pass"] / outcome.total)

    # -- showing ------------------------------------------------------------------------------------------------------

    def _idle(self) -> None:
        self._show(dict.fromkeys(OUTCOMES, 0), 0, 0)
        self.elapsed.setText("")
        self.now_line.setText("")
        self._phase("idle")

    def _phase(self, name: str) -> None:
        self.ring.set_phase(text_for(f"gui.run.phase.{name}"))

    def _show(self, counts: Mapping[str, int], done: int, total: int) -> None:
        self._counts = dict(counts)
        self._done, self._total = done, total
        for outcome, label in self.tiles.items():
            number = counts.get(outcome, 0)
            tone = "muted" if not number else "text" if outcome == "not_run" else outcome
            if label.property("tone") != tone:
                theme.mark(label, tone=tone)
            label.setText(str(number))
            label.setAccessibleName(f"{text_for(_TILES[outcome])} {number}")
        self.count_line.setText(
            text_for("gui.run.done_of", done=done, total=total) if total else text_for("gui.run.no_tests")
        )
        self.bar.setRange(0, max(total, 1))
        self.bar.setValue(min(done, total))
        self.ring.set_rate(_rate(counts))
        self._buttons()

    def _buttons(self) -> None:
        if self._running:
            key, enabled = "gui.tree.cancel", not self._cancelling
        else:
            key, enabled = "gui.run.again" if self._ran else "gui.run.start", self._can_run
        self.run_button.setText(text_for(key))
        self.run_button.setEnabled(enabled)
        # Results holds the run before until this one ends.
        self.problems_button.setEnabled(
            not self._running and any(self._counts.get(name, 0) for name in _PROBLEMS)
        )

    def _seconds(self, seconds: float) -> None:
        self.elapsed.setText(text_for("gui.unit.seconds", seconds=f"{seconds:.1f}"))

    def _tick(self) -> None:
        self._seconds(time.monotonic() - self._started)

    def _flash(self) -> None:
        """One flash at a time; rows that arrive while it fades share it."""
        if self._delegate.flashing() or self.ring.still or not self.feed.isVisible():
            return
        self._delegate.since = self.feed_model.arrived
        motion.animate(self._delegate, b"strength", 0.0, theme.MOTION["flash"], 1.0)

    # -- what the user does -------------------------------------------------------------------------------------------

    def _run_clicked(self) -> None:
        (self.cancel_requested if self._running else self.run_requested).emit()

    def _choose(self, index: QModelIndex) -> None:
        self.result_chosen.emit(index.data(Qt.ItemDataRole.UserRole))

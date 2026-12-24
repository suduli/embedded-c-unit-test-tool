# implements: TOOL-UIX-250
"""One bar of line coverage per unit, each a row that can be chosen with the mouse or the keyboard."""

from __future__ import annotations

from collections.abc import Sequence

from PySide6.QtCore import Property, QEvent, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFontMetrics, QKeyEvent, QPainter, QPaintEvent, QPen
from PySide6.QtWidgets import QAbstractButton, QLabel, QSizePolicy, QVBoxLayout, QWidget

from ectt.core.text import message as text_for
from ectt.gui import motion, theme
from ectt.gui.coverage import LOW_COVERAGE, percent

__all__ = ["CoverageBars"]

#: The narrowest a row asks to be, and the share of it a long name may take.
_MIN_WIDTH = theme.SPACE_4 * 20
_NAME_SHARE = 0.4


class _Row(QAbstractButton):
    def __init__(self, environment: str, unit: str) -> None:
        super().__init__()
        self.environment, self.unit = environment, unit
        self.percent = 0.0
        self.label = unit
        self.name_column = 0
        self._figure = ""
        self._fill = 0.0
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def _get_fill(self) -> float:
        return self._fill

    def _set_fill(self, value: float) -> None:
        self._fill = value
        self.update()

    fill = Property(float, _get_fill, _set_fill)

    @property
    def low(self) -> bool:
        return self.percent < LOW_COVERAGE

    def set_value(self, label: str, covered: int, total: int) -> bool:
        """Take the new figure; True when the bar has to move."""
        value = 100 * covered / total
        changed = value != self.percent or self._figure == ""
        self.label, self.percent, self._figure = label, value, percent(covered, total)
        name = text_for("gui.bars.value", name=label, percent=self._figure)
        self.setAccessibleName(f"{name}, {text_for('gui.bars.low')}" if self.low else name)
        self.setToolTip("" if "<" in label else label)  # a tooltip would read markup in a name
        self.update()
        return changed

    def sizeHint(self) -> QSize:
        return QSize(_MIN_WIDTH, theme.TARGET)

    def minimumSizeHint(self) -> QSize:
        return self.sizeHint()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        key = event.key()
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.click()
        elif key in (Qt.Key.Key_Up, Qt.Key.Key_Down):
            owner = self.parentWidget()
            if isinstance(owner, CoverageBars):
                owner.step(self, -1 if key == Qt.Key.Key_Up else 1)
        else:
            super().keyPressEvent(event)

    def paintEvent(self, event: QPaintEvent) -> None:
        palette = theme.current()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        whole = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        if self.underMouse() or self.isDown():
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(palette.selection if self.isDown() else palette.surface_raised))
            painter.drawRoundedRect(whole, theme.SPACE_2, theme.SPACE_2)
        if self.hasFocus():
            painter.setPen(QPen(QColor(palette.accent), 2))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(whole, theme.SPACE_2, theme.SPACE_2)
        self._paint_columns(painter, palette)

    def _paint_columns(self, painter: QPainter, palette: theme.Palette) -> None:
        mono = theme.mono_font()
        figure_width = QFontMetrics(mono).horizontalAdvance("100.0%")
        low_word = text_for("gui.bars.low")
        low_width = self.fontMetrics().horizontalAdvance(low_word)
        height, gap = self.height(), theme.SPACE_3
        left, right = theme.SPACE_2, self.width() - theme.SPACE_2
        name_width = min(self.name_column, int(self.width() * _NAME_SHARE))
        middle = Qt.AlignmentFlag.AlignVCenter

        painter.setPen(QColor(palette.text))
        name = self.fontMetrics().elidedText(self.label, Qt.TextElideMode.ElideMiddle, name_width)
        painter.drawText(left, 0, name_width, height, middle, name)

        figure_left = right - low_width - gap - figure_width
        painter.setFont(mono)
        painter.drawText(figure_left, 0, figure_width, height, middle | Qt.AlignmentFlag.AlignRight,
                         f"{self._figure}%")
        painter.setFont(self.font())
        if self.low:
            painter.setPen(QColor(palette.timeout))
            painter.drawText(right - low_width, 0, low_width, height, middle, low_word)

        start = left + name_width + gap
        track = QRectF(start + 0.5, (height - theme.SPACE_3) / 2 + 0.5, figure_left - gap - start, theme.SPACE_3)
        if track.width() <= 0:
            return
        painter.setPen(QPen(QColor(palette.border), 1))
        painter.setBrush(QColor(palette.surface_alt))
        painter.drawRoundedRect(track, theme.SPACE_1, theme.SPACE_1)
        filled = track.width() * self._fill / 100
        if filled > 0:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(palette.timeout if self.low else palette.pass_))
            radius = min(theme.SPACE_1, filled / 2)
            painter.drawRoundedRect(QRectF(track.x(), track.y(), filled, track.height()), radius, radius)


class CoverageBars(QWidget):
    """The bars of all units. A long list needs a scroll area around it."""

    chosen = Signal(str, str)  # environment, unit
    moved = Signal(object)  # the row an arrow key moved the focus to: a scroll area follows only the Tab key

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.rows: list[_Row] = []
        self.setProperty("own_spacing", True)
        self.setAccessibleName(text_for("gui.bars.label"))
        self._none = QLabel(text_for("gui.bars.none"))
        self._none.setWordWrap(True)
        self._none.setContentsMargins(theme.SPACE_2, 0, theme.SPACE_2, 0)  # in line with the rows' text
        theme.mark(self._none, tone="muted")
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(theme.SPACE_1)
        self._layout.addWidget(self._none)
        self._layout.addStretch()

    def show_units(self, rows: Sequence[tuple[str, str, int, int]]) -> None:
        """Show (environment, unit, covered, total) rows; a unit with nothing to cover is left out."""
        measured = [row for row in rows if row[3]]
        keys = [(environment, unit) for environment, unit, _covered, _total in measured]
        if keys != [(row.environment, row.unit) for row in self.rows]:
            self._replace(keys)
        several = len({environment for environment, _unit in keys}) > 1
        visible = self.isVisible()  # the rows themselves are not shown yet on the first call
        for row, (environment, unit, covered, total) in zip(self.rows, measured, strict=True):
            label = f"{unit} ({environment})" if several else unit
            if row.set_value(label, covered, total):
                motion.animate(row, b"fill", row.percent, theme.MOTION["emphasis"] if visible else 0)
        self._align()
        self._none.setVisible(not self.rows)

    def step(self, row: QWidget, by: int) -> None:
        """Move the focus ``by`` rows from ``row``, stopping at either end."""
        index = next(i for i, other in enumerate(self.rows) if other is row)
        to = self.rows[max(0, min(index + by, len(self.rows) - 1))]
        to.setFocus(Qt.FocusReason.TabFocusReason)
        self.moved.emit(to)

    def _replace(self, keys: list[tuple[str, str]]) -> None:
        old = {(row.environment, row.unit): row for row in self.rows}
        focused = next((key for key, row in old.items() if row.hasFocus()), None)
        for row in self.rows:
            self._layout.removeWidget(row)
            row.hide()
            row.deleteLater()
        self.rows = []
        for index, key in enumerate(keys):
            row = _Row(*key)
            if key in old:  # the bar carries on from where it was, so an unchanged figure does not grow again
                row.percent = old[key].percent
                row._set_fill(old[key]._fill)
            row.clicked.connect(lambda _checked=False, k=key: self.chosen.emit(*k))
            self._layout.insertWidget(index, row)
            self.rows.append(row)
            if self.isVisible():
                row.show()  # now, not at the next turn of the event loop: a hidden row cannot take the focus back
            if key == focused:
                row.setFocus()

    def _align(self) -> None:
        """One name column for every row, so the bars start and end together."""
        widest = max((row.fontMetrics().horizontalAdvance(row.label) for row in self.rows), default=0)
        for row in self.rows:
            row.name_column = widest
            row.update()

    def changeEvent(self, event: QEvent) -> None:
        super().changeEvent(event)
        if event.type() == QEvent.Type.FontChange and hasattr(self, "rows"):
            self._align()

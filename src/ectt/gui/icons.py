"""The toolbar's icons: a few outlines drawn for this project, coloured from the palette.

An icon never stands alone: each is shown beside its action's name.
"""

from __future__ import annotations

from PySide6.QtCore import QByteArray, QSize, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

from ectt.gui import theme

__all__ = ["icon", "logo"]

_SHAPES = {
    "run": '<path d="M7 4l13 8-13 8z"/>',
    "cancel": '<rect x="5" y="5" width="14" height="14" rx="2"/>',
    "build": '<path d="M12 3l8 4.5v9L12 21l-8-4.5v-9z"/><path d="M4 7.5l8 4.5 8-4.5M12 12v9"/>',
    "coverage": '<path d="M4 20h16"/><path d="M7 20v-6M12 20V5M17 20v-10"/>',
    "report": '<path d="M6 3h8l4 4v14H6z"/><path d="M9 12h6M9 16h6"/>',
    "theme": '<circle cx="12" cy="12" r="8"/><path d="M12 4v16M12 8h6.9M12 12h8M12 16h6.9"/>',
    "motion": '<path d="M3 8h10M3 12h7M3 16h10"/><path d="M15 6l6 6-6 6"/>',
    "all_tools": '<path d="M4 4h6v6H4zM14 4h6v6h-6zM4 14h6v6H4zM14 14h6v6h-6z"/>',
    "home": '<path d="M4 11l8-7 8 7v9h-5v-6H9v6H4z"/>',
}
_LOGO = '<path d="M12 2l9 5v10l-9 5-9-5V7z"/><path d="M12 7v10M7 9.5l10 5M17 9.5l-10 5"/>'
_RATIO = 2  # drawn at twice the size, so it stays sharp on a scaled screen


def _draw(shape: str, colour: str, size: int) -> QPixmap:
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{colour}" '
        f'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">{shape}</svg>'
    )
    pixmap = QPixmap(QSize(size, size) * _RATIO)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    QSvgRenderer(QByteArray(svg.encode("utf-8"))).render(painter)
    painter.end()
    pixmap.setDevicePixelRatio(_RATIO)
    return pixmap


def icon(name: str, *, on_accent: bool = False) -> QIcon:
    """The named icon in the current scheme's colours; ask again after the scheme changes."""
    palette = theme.current()
    made = QIcon(_draw(_SHAPES[name], palette.accent_text if on_accent else palette.text, 20))
    made.addPixmap(_draw(_SHAPES[name], palette.muted, 20), QIcon.Mode.Disabled)
    return made


def logo(size: int = 28) -> QPixmap:
    return _draw(_LOGO, theme.current().accent, size)

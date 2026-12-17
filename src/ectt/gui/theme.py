"""Colours and spacing for the window: one palette per colour scheme, one stylesheet, one spacing scale.

The palettes and the contrast arithmetic need no Qt, so a test can check every text and background pair. The window
follows the Windows light or dark setting and changes live when that setting changes. Every colour in the GUI comes
from here; status is also written as text, so colour is never the only signal.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

#: The spacing scale, in pixels. Layouts and the stylesheet use only these.
SPACE_1, SPACE_2, SPACE_3, SPACE_4 = 4, 8, 12, 16


@dataclass(frozen=True)
class Palette:
    window: str
    surface: str
    surface_alt: str
    border: str
    text: str
    muted: str
    accent: str
    accent_text: str
    pass_: str
    fail: str
    error: str
    timeout: str
    stale: str
    mark: str
    mark_text: str


DARK = Palette(
    window="#1b1d22",
    surface="#23262d",
    surface_alt="#292d35",
    border="#717a8c",
    text="#eceef2",
    muted="#b4bac6",
    accent="#7cb7ff",
    accent_text="#0b1626",
    pass_="#86e09a",
    fail="#ffa8a8",
    error="#ffbf7a",
    timeout="#ecd36b",
    stale="#d3b0ff",
    mark="#ffd54f",
    mark_text="#000000",
)

LIGHT = Palette(
    window="#f1f2f5",
    surface="#ffffff",
    surface_alt="#f6f7f9",
    border="#7b8393",
    text="#101216",
    muted="#454b57",
    accent="#0a4fa3",
    accent_text="#ffffff",
    pass_="#0b5f24",
    fail="#9b1616",
    error="#7a4200",
    timeout="#5e5000",
    stale="#59289a",
    mark="#ffd54f",
    mark_text="#000000",
)

#: Colour scheme names, as ``QGuiApplication.styleHints().colorScheme()`` reports them.
SCHEMES = {"dark": DARK, "light": LIGHT}

#: The tree and results columns, by outcome name, to the palette field that colours them.
OUTCOME_FIELD = {"pass": "pass_", "fail": "fail", "error": "error", "timeout": "timeout"}

#: Pairs that are drawn as text on a background: (foreground field, background field).
TEXT_PAIRS = (
    ("text", "window"),
    ("text", "surface"),
    ("text", "surface_alt"),
    ("muted", "surface"),
    ("muted", "window"),
    ("accent", "surface"),
    ("accent_text", "accent"),
    ("pass_", "surface"),
    ("fail", "surface"),
    ("error", "surface"),
    ("timeout", "surface"),
    ("stale", "surface"),
    ("mark_text", "mark"),
    ("pass_", "surface_alt"),
    ("fail", "surface_alt"),
    ("error", "surface_alt"),
    ("timeout", "surface_alt"),
    ("stale", "surface_alt"),
)

_state = {"scheme": "dark"}


def _linear(channel: int) -> float:
    value = channel / 255
    return value / 12.92 if value <= 0.03928 else ((value + 0.055) / 1.055) ** 2.4


def luminance(colour: str) -> float:
    red, green, blue = (int(colour[i : i + 2], 16) for i in (1, 3, 5))
    return 0.2126 * _linear(red) + 0.7152 * _linear(green) + 0.0722 * _linear(blue)


def contrast(first: str, second: str) -> float:
    """WCAG 2.1 contrast ratio of two ``#rrggbb`` colours (1 to 21)."""
    high, low = sorted((luminance(first), luminance(second)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def palette_for(scheme: str) -> Palette:
    return SCHEMES.get(scheme, DARK)


def current() -> Palette:
    return palette_for(_state["scheme"])


def outcome_colour(outcome: str) -> str | None:
    field = OUTCOME_FIELD.get(outcome)
    return None if field is None else str(getattr(current(), field))


def stylesheet(scheme: str) -> str:
    """Spacing and borders only; colours of the standard widgets come from the palette."""
    p = palette_for(scheme)
    return f"""
QToolTip {{ color: {p.text}; background: {p.surface_alt}; border: 1px solid {p.border}; padding: {SPACE_1}px; }}
QLineEdit, QPlainTextEdit, QTextEdit, QComboBox, QSpinBox {{
    border: 1px solid {p.border}; border-radius: 4px; padding: {SPACE_1}px {SPACE_2}px;
}}
QLineEdit:focus, QPlainTextEdit:focus, QComboBox:focus {{ border: 1px solid {p.accent}; }}
QPushButton {{
    border: 1px solid {p.border}; border-radius: 4px; padding: {SPACE_2}px {SPACE_4}px;
    background: {p.surface_alt}; color: {p.text};
}}
QPushButton:hover {{ border-color: {p.accent}; }}
QPushButton:focus {{ border: 1px solid {p.accent}; }}
QPushButton:disabled {{ color: {p.muted}; background: {p.window}; }}
QTreeView, QTableView, QListWidget {{ border: 1px solid {p.border}; alternate-background-color: {p.surface_alt}; }}
QTreeView::item, QTableView::item, QListWidget::item {{ padding: {SPACE_1}px {SPACE_2}px; }}
QHeaderView::section {{
    background: {p.surface_alt}; color: {p.text}; border: 0; border-bottom: 1px solid {p.border};
    padding: {SPACE_1}px {SPACE_2}px;
}}
QComboBox::drop-down {{ border: 0; width: {SPACE_4 + SPACE_2}px; }}
QTabBar::tab {{
    padding: {SPACE_2}px {SPACE_3}px; border: 0; border-bottom: 2px solid transparent; background: {p.window};
    color: {p.text};
}}
QTabBar::tab:selected {{ border-bottom: 2px solid {p.accent}; background: {p.surface}; }}
QTabBar::tab:hover {{ background: {p.surface_alt}; }}
QTabWidget::pane {{ border: 1px solid {p.border}; }}
QProgressBar {{ border: 1px solid {p.border}; border-radius: 4px; text-align: center; }}
QSplitter::handle {{ background: {p.window}; }}
"""


def apply_spacing(widget: Any) -> None:
    """Give the layouts of a panel the spacing scale: a panel's own layout gets margins, nested ones none."""
    from PySide6.QtWidgets import QLayout, QWidget

    for layout in widget.findChildren(QLayout):
        layout.setSpacing(SPACE_2)
        layout.setContentsMargins(*([SPACE_3] * 4 if isinstance(layout.parent(), QWidget) else [0] * 4))


def apply(app: Any, scheme: str) -> None:
    """Set the application's palette and stylesheet for ``scheme`` ('dark' or 'light')."""
    from PySide6.QtGui import QColor, QPalette

    _state["scheme"] = scheme if scheme in SCHEMES else "dark"
    p = palette_for(_state["scheme"])
    app.setStyle("Fusion")
    palette = QPalette()
    for role, colour in (
        (QPalette.ColorRole.Window, p.window),
        (QPalette.ColorRole.WindowText, p.text),
        (QPalette.ColorRole.Base, p.surface),
        (QPalette.ColorRole.AlternateBase, p.surface_alt),
        (QPalette.ColorRole.Text, p.text),
        (QPalette.ColorRole.PlaceholderText, p.muted),
        (QPalette.ColorRole.Button, p.surface_alt),
        (QPalette.ColorRole.ButtonText, p.text),
        (QPalette.ColorRole.ToolTipBase, p.surface_alt),
        (QPalette.ColorRole.ToolTipText, p.text),
        (QPalette.ColorRole.Highlight, p.accent),
        (QPalette.ColorRole.HighlightedText, p.accent_text),
        (QPalette.ColorRole.Link, p.accent),
        (QPalette.ColorRole.Mid, p.border),
        (QPalette.ColorRole.Light, p.surface_alt),
        (QPalette.ColorRole.Midlight, p.surface_alt),
        (QPalette.ColorRole.Dark, p.window),
        (QPalette.ColorRole.Shadow, p.border),
        (QPalette.ColorRole.BrightText, p.text),
        (QPalette.ColorRole.LinkVisited, p.stale),
    ):
        palette.setColor(role, QColor(colour))
    for role in (QPalette.ColorRole.Text, QPalette.ColorRole.WindowText, QPalette.ColorRole.ButtonText):
        palette.setColor(QPalette.ColorGroup.Disabled, role, QColor(p.muted))
    app.setPalette(palette)
    app.setStyleSheet(stylesheet(_state["scheme"]))


def scheme_of(app: Any) -> str:
    """The Windows colour scheme as 'dark' or 'light' (light when it cannot be told)."""
    from PySide6.QtCore import Qt

    return "dark" if app.styleHints().colorScheme() == Qt.ColorScheme.Dark else "light"


def install(app: Any) -> None:
    """Apply the system scheme now and again whenever Windows changes it."""
    apply(app, scheme_of(app))
    app.styleHints().colorSchemeChanged.connect(lambda _scheme: apply(app, scheme_of(app)))

"""Colours, type, spacing and timing for the window: one palette per colour scheme, one stylesheet.

The palettes and the contrast arithmetic need no Qt, so a test can check every text and background pair. The window
follows the system's light or dark setting, live, unless the user picks one in the View menu. Every colour in the GUI
comes from here; status is also written as text, so colour is never the only signal.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ectt.gui import settings

#: The spacing scale, in pixels. Layouts and the stylesheet use only these.
SPACE_1, SPACE_2, SPACE_3, SPACE_4 = 4, 8, 12, 16
#: The least height of a main button (WCAG 2.1 SC 2.5.5, AAA).
TARGET = 44

#: Durations in milliseconds. ``toast`` is how long a message stays, not an animation.
MOTION = {"instant": 0, "fast": 150, "normal": 200, "emphasis": 300, "flash": 400, "toast": 6000}

#: NL is the cut without ligatures: "!=" must look like what is in the file.
UI_FONT, MONO_FONT = "Inter", "JetBrains Mono NL"
_ASSETS = Path(__file__).parent / "assets"

PREFERENCES = ("system", "dark", "light")


@dataclass(frozen=True)
class Palette:
    window: str
    surface: str
    surface_alt: str
    surface_raised: str
    border: str  # of a control: 3:1 against every surface
    divider: str  # between regions that hold no control: decoration, so no contrast rule
    text: str
    muted: str
    accent: str
    accent_text: str
    pass_: str
    fail: str
    error: str
    timeout: str
    stale: str
    info: str
    selection: str  # a chosen row
    line_mark: str  # the source line something points at
    glow: str  # the halo of the running view
    mark: str
    mark_text: str


DARK = Palette(
    window="#070b12",
    surface="#0d1420",
    surface_alt="#121b2a",
    surface_raised="#18243a",
    border="#647a9e",
    divider="#2a3a55",
    text="#e8eef8",
    muted="#a9b6c9",
    accent="#5ce1e6",
    accent_text="#04121a",
    pass_="#7ee2a8",
    fail="#ff9e9e",
    error="#ffb27a",
    timeout="#ffcf70",
    stale="#d3b0ff",
    info="#8fc7ff",
    selection="#143a4a",
    line_mark="#33250d",
    glow="#5ce1e6",
    mark="#ffcf70",
    mark_text="#000000",
)

LIGHT = Palette(
    window="#eef2f7",
    surface="#ffffff",
    surface_alt="#f4f7fb",
    surface_raised="#ffffff",
    border="#76839a",
    divider="#b3bfd0",
    text="#0c1220",
    muted="#3d4757",
    accent="#00566e",
    accent_text="#ffffff",
    pass_="#0b5526",
    fail="#93101a",
    error="#7a3a00",
    timeout="#5e3f00",
    stale="#59289a",
    info="#0a4a8f",
    selection="#cfe6ee",
    line_mark="#fff1c9",
    glow="#00566e",
    mark="#ffd54f",
    mark_text="#000000",
)

#: Colour scheme names, as ``QGuiApplication.styleHints().colorScheme()`` reports them.
SCHEMES = {"dark": DARK, "light": LIGHT}

#: The tree and results columns, by outcome name, to the palette field that colours them.
OUTCOME_FIELD = {"pass": "pass_", "fail": "fail", "error": "error", "timeout": "timeout"}

#: What a label can say through ``set_tone``, to the palette field that colours it.
TONES = {**OUTCOME_FIELD, "muted": "muted", "accent": "accent", "info": "info", "stale": "stale", "text": "text"}

#: Pairs that are drawn as text on a background: (foreground field, background field).
TEXT_PAIRS = (
    *((tone, surface) for tone in dict.fromkeys(TONES.values())
      for surface in ("window", "surface", "surface_alt", "surface_raised", "line_mark")),
    ("text", "selection"),
    ("accent_text", "accent"),
    ("mark_text", "mark"),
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
    """Shape, spacing and the colours a palette role cannot give. Sizes of type are in points, so they follow the DPI."""
    p = palette_for(scheme)
    # A focused control has a 2 px ring; one pixel less padding keeps it from moving.
    tight_1, tight_2, tight_4 = SPACE_1 - 1, SPACE_2 - 1, SPACE_4 - 1
    tones = "\n".join(f'QLabel[tone="{name}"] {{ color: {getattr(p, field)}; }}' for name, field in TONES.items())
    icons = (_ASSETS / "icons").as_posix()
    return f"""
QToolTip {{ color: {p.text}; background: {p.surface_raised}; border: 1px solid {p.border}; padding: {SPACE_1}px; }}
QLineEdit, QPlainTextEdit, QTextEdit, QComboBox, QSpinBox {{
    border: 1px solid {p.border}; border-radius: {SPACE_2}px; padding: {SPACE_1}px {SPACE_2}px;
    background: {p.surface}; selection-background-color: {p.accent}; selection-color: {p.accent_text};
}}
QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus, QComboBox:focus, QSpinBox:focus {{
    border: 2px solid {p.accent}; padding: {tight_1}px {tight_2}px;
}}
QPlainTextEdit, QLabel[mono="true"], QTreeView, QTableView, QListView {{
    font-family: "{MONO_FONT}", "Consolas", "monospace"; font-size: 9pt;
}}
QPushButton {{
    border: 1px solid {p.border}; border-radius: {SPACE_2}px; padding: {SPACE_2}px {SPACE_4}px;
    background: {p.surface_alt}; color: {p.text}; font-weight: 600;
}}
QPushButton:hover {{ border-color: {p.accent}; background: {p.surface_raised}; }}
QPushButton:pressed {{ background: {p.selection}; }}
QPushButton:focus {{ border: 2px solid {p.accent}; padding: {tight_2}px {tight_4}px; }}
QPushButton[primary="true"] {{ background: {p.accent}; color: {p.accent_text}; border-color: {p.accent}; }}
QPushButton[primary="true"]:hover {{ border-color: {p.text}; }}
QPushButton[primary="true"]:pressed {{ background: {p.surface_raised}; color: {p.text}; }}
QPushButton[primary="true"]:focus {{ border-color: {p.text}; }}
QPushButton:disabled, QPushButton[primary="true"]:disabled {{
    color: {p.muted}; background: {p.window}; border: 1px solid {p.divider};
}}
QFrame[card="true"] {{ background: {p.surface}; border: 1px solid {p.divider}; border-radius: {SPACE_3}px; }}
QFrame[card="true"][active="true"] {{ border: 1px solid {p.glow}; }}
QFrame[card="raised"] {{ background: {p.surface_raised}; border: 1px solid {p.accent}; border-radius: {SPACE_3}px; }}
QFrame[card="true"] QLabel, QFrame[card="raised"] QLabel {{ background: transparent; border: 0; }}
QLabel[kind="title"] {{ font-size: 15pt; font-weight: 600; }}
QLabel[kind="heading"] {{ font-size: 11pt; font-weight: 600; }}
QLabel[kind="eyebrow"] {{ font-size: 8pt; font-weight: 600; color: {p.muted}; }}
QLabel[kind="step"] {{ font-weight: 600; }}
QLabel[kind="chip"] {{
    border: 1px solid {p.border}; border-radius: {SPACE_2}px; padding: 2px {SPACE_2}px; background: {p.surface_alt};
    font-weight: 600;
}}
QLabel[kind="figure"] {{ font-family: "{MONO_FONT}", "Consolas", "monospace"; font-size: 20pt; }}
{tones}
QTreeView, QTableView, QListView {{
    border: 1px solid {p.divider}; border-radius: {SPACE_1}px; background: {p.surface};
    alternate-background-color: {p.surface_alt}; outline: 0;
}}
QTreeView:focus, QTableView:focus, QListView:focus {{ border: 1px solid {p.accent}; }}
QTreeView::item, QTableView::item, QListView::item {{ padding: {SPACE_1}px {SPACE_2}px; }}
QTreeView::item:hover, QListView::item:hover {{ background: {p.surface_raised}; }}
QTreeView::item:selected, QTableView::item:selected, QListView::item:selected {{
    background: {p.selection}; color: {p.text};
}}
QHeaderView::section {{
    background: {p.surface_alt}; color: {p.muted}; border: 0; border-bottom: 1px solid {p.divider};
    padding: {SPACE_1}px {SPACE_2}px; font-weight: 600;
}}
QTableCornerButton::section {{ background: {p.surface_alt}; border: 0; }}
QComboBox::drop-down {{ border: 0; width: {SPACE_4 + SPACE_2}px; }}
QComboBox::down-arrow {{ image: url("{icons}/chevron-{scheme}.svg"); width: {SPACE_4}px; height: {SPACE_4}px; }}
QCheckBox::indicator, QListView::indicator {{
    width: {SPACE_4}px; height: {SPACE_4}px; border: 1px solid {p.border}; border-radius: {SPACE_1}px;
    background: {p.surface};
}}
QCheckBox::indicator:focus, QCheckBox::indicator:hover {{ border-color: {p.accent}; }}
QCheckBox::indicator:checked, QListView::indicator:checked {{
    background: {p.accent}; border-color: {p.accent}; image: url("{icons}/tick-{scheme}.svg");
}}
QTabBar::tab {{
    padding: {SPACE_2}px {SPACE_3}px; border: 0; border-bottom: 2px solid transparent; background: transparent;
    color: {p.muted}; font-weight: 600;
}}
QTabBar::tab:selected {{ border-bottom: 2px solid {p.accent}; color: {p.text}; }}
QTabBar::tab:hover {{ color: {p.text}; background: {p.surface_alt}; }}
QTabBar::tab:focus {{ border: 2px solid {p.accent}; }}
QTabWidget::pane {{ border: 0; border-top: 1px solid {p.divider}; }}
QProgressBar {{
    border: 1px solid {p.border}; border-radius: {SPACE_1}px; text-align: center; background: {p.surface_alt};
}}
QProgressBar::chunk {{ background: {p.accent}; border-radius: {SPACE_1}px; }}
QProgressBar[thin="true"] {{ max-height: {SPACE_2}px; min-height: {SPACE_2}px; }}
QMenuBar {{ background: {p.surface}; }}
QMenuBar::item {{ padding: {SPACE_1}px {SPACE_3}px; background: transparent; }}
QMenuBar::item:selected, QMenu::item:selected {{ background: {p.selection}; color: {p.text}; }}
QMenu {{ background: {p.surface_raised}; border: 1px solid {p.border}; padding: {SPACE_1}px; }}
QMenu::item {{ padding: {SPACE_2}px {SPACE_4 + SPACE_2}px; }}
QMenu::item:disabled {{ color: {p.muted}; }}
QMenu::separator {{ height: 1px; background: {p.divider}; margin: {SPACE_1}px; }}
QToolBar {{
    background: {p.surface}; border: 0; border-bottom: 1px solid {p.divider}; padding: {SPACE_2}px {SPACE_3}px;
    spacing: {SPACE_2}px;
}}
QToolButton {{
    border: 1px solid {p.border}; border-radius: {SPACE_2}px; padding: {SPACE_2}px {SPACE_3}px;
    background: {p.surface_alt}; color: {p.text}; font-weight: 600;
}}
QToolButton:hover {{ border-color: {p.accent}; background: {p.surface_raised}; }}
QToolButton:pressed, QToolButton:checked {{ background: {p.selection}; border-color: {p.accent}; }}
QToolButton:focus {{ border: 2px solid {p.accent}; padding: {tight_2}px {SPACE_3 - 1}px; }}
QToolButton[primary="true"] {{ background: {p.accent}; color: {p.accent_text}; border-color: {p.accent}; }}
QToolButton[primary="true"]:hover, QToolButton[primary="true"]:focus {{ border-color: {p.text}; }}
QToolButton:disabled, QToolButton[primary="true"]:disabled {{ color: {p.muted}; background: {p.window}; border: 1px solid {p.divider}; }}
QDockWidget {{ font-weight: 600; }}
QDockWidget::title {{ background: {p.surface_alt}; padding: {SPACE_1}px {SPACE_3}px; }}
QStatusBar {{ background: {p.surface}; border-top: 1px solid {p.divider}; }}
QStatusBar::item {{ border: 0; }}
QMainWindow::separator {{ background: {p.divider}; width: {SPACE_1}px; height: {SPACE_1}px; }}
QMainWindow::separator:hover {{ background: {p.accent}; }}
QSplitter::handle {{ background: {p.window}; }}
QSplitter::handle:hover {{ background: {p.accent}; }}
QScrollBar:vertical {{ background: transparent; width: {SPACE_3}px; margin: 0; }}
QScrollBar:horizontal {{ background: transparent; height: {SPACE_3}px; margin: 0; }}
QScrollBar::handle {{ background: {p.border}; border-radius: {SPACE_1}px; margin: 2px; }}
QScrollBar::handle:vertical {{ min-height: {SPACE_4 + SPACE_2}px; }}
QScrollBar::handle:horizontal {{ min-width: {SPACE_4 + SPACE_2}px; }}
QScrollBar::handle:hover {{ background: {p.accent}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QScrollArea {{ border: 0; }}
"""


def mark(widget: Any, **properties: Any) -> Any:
    """Set the properties the stylesheet selects on (``card``, ``tone``, ``kind``, ...) and restyle the widget.

    Qt reads them only when it polishes a widget, so a change to one already shown needs this.
    """
    for name, value in properties.items():
        widget.setProperty(name, value)
    widget.style().unpolish(widget)
    widget.style().polish(widget)
    return widget


def primary(button: Any) -> Any:
    """Make ``button`` the main action of its view: filled, and tall enough to hit easily."""
    button.setMinimumHeight(TARGET)
    return mark(button, primary=True)


def mono_font(points: float = 9.0) -> Any:
    from PySide6.QtGui import QFont

    font = QFont([MONO_FONT, "Consolas", "monospace"])
    font.setStyleHint(QFont.StyleHint.Monospace)
    font.setPointSizeF(points)
    return font


def load_fonts() -> bool:
    """Add the bundled fonts; False when any cannot be read, and the system's fonts stand in."""
    from PySide6.QtGui import QFontDatabase

    paths = sorted((_ASSETS / "fonts").glob("*.ttf"))
    return bool(paths) and -1 not in [QFontDatabase.addApplicationFont(str(path)) for path in paths]


def apply_spacing(widget: Any) -> None:
    """Give the layouts of a panel the spacing scale: a panel's own layout gets margins, nested ones none."""
    from PySide6.QtWidgets import QLayout, QWidget

    for layout in widget.findChildren(QLayout):
        owner = layout.parentWidget()
        if owner is not None and owner.property("own_spacing"):
            continue  # a painted or card view that sets its own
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
    """The system's colour scheme as 'dark' or 'light' (light when it cannot be told)."""
    from PySide6.QtCore import Qt

    return "dark" if app.styleHints().colorScheme() == Qt.ColorScheme.Dark else "light"


def preference() -> str:
    """What the user chose in the View menu: 'system' unless a known scheme was saved."""
    saved = str(settings.store().value("theme", "system"))
    return saved if saved in PREFERENCES else "system"


def set_preference(app: Any, choice: str) -> None:
    """Remember ``choice`` and show it now."""
    settings.store().setValue("theme", choice if choice in PREFERENCES else "system")
    refresh(app)


def refresh(app: Any) -> None:
    """Show the scheme the preference asks for."""
    from PySide6.QtCore import Qt

    chosen = preference()
    hints = app.styleHints()
    if hasattr(hints, "setColorScheme"):  # Qt 6.8: also gives the window frame the same scheme
        wanted = {"dark": Qt.ColorScheme.Dark, "light": Qt.ColorScheme.Light}.get(chosen, Qt.ColorScheme.Unknown)
        hints.blockSignals(True)
        hints.setColorScheme(wanted)
        hints.blockSignals(False)
    apply(app, scheme_of(app) if chosen == "system" else chosen)


def install(app: Any) -> None:
    """Apply the fonts and the scheme now, and the scheme again whenever the system changes it."""
    from PySide6.QtGui import QFont

    load_fonts()
    font = QFont([UI_FONT, "Segoe UI", app.font().family()])
    font.setPointSizeF(10)
    app.setFont(font)
    refresh(app)
    app.styleHints().colorSchemeChanged.connect(lambda _scheme: _follow(app))


def _follow(app: Any) -> None:
    if preference() == "system":
        apply(app, scheme_of(app))

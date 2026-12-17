# verifies: TOOL-UIX-030
"""The palettes: every text and background pair is readable, and the window follows the colour scheme."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from ectt.gui import theme


@pytest.mark.parametrize("scheme", ["dark", "light"])
def test_every_text_pair_meets_wcag_aaa_for_body_text(scheme: str) -> None:
    palette = theme.palette_for(scheme)
    for foreground, background in theme.TEXT_PAIRS:
        ratio = theme.contrast(getattr(palette, foreground), getattr(palette, background))
        assert ratio >= 7.0, (scheme, foreground, background, round(ratio, 2))


def test_contrast_arithmetic_matches_the_wcag_reference_values() -> None:
    assert theme.contrast("#000000", "#ffffff") == pytest.approx(21.0)
    assert theme.contrast("#777777", "#ffffff") == pytest.approx(4.48, abs=0.01)
    assert theme.contrast("#ffffff", "#ffffff") == pytest.approx(1.0)


def test_unknown_scheme_falls_back_to_dark_and_unknown_outcome_has_no_colour() -> None:
    assert theme.palette_for("sepia") is theme.DARK
    assert theme.outcome_colour("not_run") is None


def test_stylesheet_uses_only_palette_colours_and_the_spacing_scale() -> None:
    for scheme, palette in theme.SCHEMES.items():
        sheet = theme.stylesheet(scheme)
        allowed = {value.lower() for value in vars(palette).values()} | {"transparent"}
        for colour in re.findall(r"#[0-9a-fA-F]{6}", sheet):
            assert colour.lower() in allowed, (scheme, colour)
        scale = {theme.SPACE_1, theme.SPACE_2, theme.SPACE_3, theme.SPACE_4, theme.SPACE_4 + theme.SPACE_2, 4, 2, 1}
        for pixels in re.findall(r"(\d+)px", sheet):
            assert int(pixels) in scale, (scheme, pixels)


def test_gui_code_has_no_colour_literals_outside_the_theme() -> None:
    folder = Path(theme.__file__).parent
    for path in folder.glob("*.py"):
        if path.name == "theme.py":
            continue
        assert not re.search(r"#[0-9a-fA-F]{6}\b|QColor\(\s*\d", path.read_text(encoding="utf-8")), path.name


def test_applying_a_scheme_sets_the_palette_and_the_window_follows_a_change() -> None:
    pytest.importorskip("PySide6")
    from PySide6.QtGui import QColor, QPalette
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    theme.apply(app, "light")
    assert app.palette().color(QPalette.ColorRole.Window) == QColor(theme.LIGHT.window)
    assert theme.current() is theme.LIGHT
    theme.apply(app, "dark")
    assert app.palette().color(QPalette.ColorRole.Window) == QColor(theme.DARK.window)
    assert theme.current() is theme.DARK

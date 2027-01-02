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
        steps = {theme.SPACE_1, theme.SPACE_2, theme.SPACE_3, theme.SPACE_4, theme.SPACE_4 + theme.SPACE_2}
        # A focus ring is one pixel wider than the border it replaces, so its padding is one pixel less.
        scale = steps | {step - 1 for step in steps} | {0, 1, 2}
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


@pytest.mark.parametrize("scheme", ["dark", "light"])
def test_borders_reach_three_to_one_against_the_surfaces_they_separate(scheme: str) -> None:
    palette = theme.palette_for(scheme)
    for background in (palette.window, palette.surface, palette.surface_alt, palette.surface_raised):
        assert theme.contrast(palette.border, background) >= 3.0, (scheme, background)


def _loaded_window(tmp_path: Path):  # type: ignore[no-untyped-def]
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication

    from ectt.exh.results import AssertionFailure, SourceLocation, finalize_result
    from ectt.gui.window import MainWindow
    from ectt.rep.tree import unit_key
    from tests.rep.test_tree import UNIT, _case, _project, _record, _write_run

    QApplication.instance() or QApplication([])
    cases = [_case("c.1", "add"), _case("c.2", "add")]
    project = _project(tmp_path, cases)
    failure = AssertionFailure("sum", "1", "2", SourceLocation("calc.c", 3))
    failed = finalize_result("c.2", "fail", cases[1].content_digest, failures=(failure,))
    _write_run(project, unit_key(UNIT), [_record(cases[0], "pass"), failed])
    window = MainWindow()
    assert window.project.open_project(str(tmp_path)) and window.tree.load()
    return window


def test_tree_measures_the_name_column_once_per_rebuild_and_keeps_a_dragged_width(tmp_path: Path) -> None:
    window = _loaded_window(tmp_path)
    panel = window.tree
    calls: list[int] = []
    original = panel._fit_name
    panel._fit_name = lambda: (calls.append(1), original())[1]  # type: ignore[method-assign]
    panel.view.collapseAll()
    calls.clear()
    panel.show_tree()
    assert len(calls) == 1  # one measurement however many nodes are opened
    panel.view.setColumnWidth(0, 700)
    panel.view.collapse(panel.model.index(0, 0))
    panel.view.expand(panel.model.index(0, 0))
    assert panel.view.columnWidth(0) >= 700


def test_cell_colours_follow_a_scheme_change_without_a_reload(tmp_path: Path) -> None:
    window = _loaded_window(tmp_path)
    from PySide6.QtGui import QColor
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance()
    theme.apply(app, "dark")
    cell = window.tree.model.invisibleRootItem().child(0, 1)  # the Pass column of the project node
    assert cell is not None and cell.foreground().color() == QColor(theme.DARK.pass_)
    theme.apply(app, "light")
    cell = window.tree.model.invisibleRootItem().child(0, 1)
    assert cell is not None and cell.foreground().color() == QColor(theme.LIGHT.pass_)
    theme.apply(app, "dark")


def test_every_tone_a_label_can_take_is_in_the_contrast_check() -> None:
    """verifies: TOOL-UIX-340"""
    for field in theme.TONES.values():
        assert {(field, surface) for surface in ("window", "surface", "surface_alt", "surface_raised", "line_mark")} <= set(
            theme.TEXT_PAIRS
        )


def test_durations_are_whole_milliseconds_and_a_message_stays_long_enough_to_read() -> None:
    assert all(isinstance(value, int) and value >= 0 for value in theme.MOTION.values())
    assert theme.MOTION["toast"] >= 4000


def test_a_theme_choice_is_kept_and_an_unknown_one_means_the_system() -> None:
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication

    from ectt.gui import settings

    app = QApplication.instance() or QApplication([])
    assert theme.preference() == "system"
    for choice, palette in (("light", theme.LIGHT), ("dark", theme.DARK)):
        theme.set_preference(app, choice)
        assert theme.preference() == choice and theme.current() is palette
    theme._follow(app)  # the system changed: a chosen theme does not
    assert theme.current() is theme.DARK
    settings.store().setValue("theme", "sepia")
    assert theme.preference() == "system"
    theme.set_preference(app, "sepia")
    assert settings.store().value("theme") == "system"
    theme.apply(app, "dark")


def test_the_bundled_fonts_load_and_missing_ones_are_no_error(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    pytest.importorskip("PySide6")
    from PySide6.QtGui import QFontDatabase
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication([])
    assert theme.load_fonts()
    assert {theme.UI_FONT, theme.MONO_FONT} <= set(QFontDatabase.families())
    monkeypatch.setattr(theme, "_ASSETS", tmp_path)
    assert not theme.load_fonts()
    (tmp_path / "broken.ttf").write_bytes(b"not a font")
    assert not theme.load_fonts()

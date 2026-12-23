# verifies: TOOL-UIX-090, TOOL-UIX-220, TOOL-UIX-250
"""The source view and the coverage bars, driven without a display (offscreen Qt)."""

from __future__ import annotations

import os
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from ectt.core.text import message as text_for
from ectt.gui import motion, theme
from ectt.gui.coveragebars import CoverageBars
from ectt.gui.sourceview import LIMIT, SourceView

CODE = "\n\n/* first\r\n   second */\r\nstatic int \U0001F600x = 1; return \"s\";\r\n\tint y;\r\n"


@pytest.fixture(scope="module")
def app() -> QApplication:
    return QApplication.instance() or QApplication(sys.argv[:1])  # type: ignore[return-value]


@pytest.fixture
def view(app: QApplication) -> Iterator[SourceView]:
    theme.apply(app, "dark")
    widget = SourceView()
    widget.resize(400, 200)
    yield widget
    widget.close()
    theme.apply(app, "dark")


def _colours(view: SourceView, line: int) -> dict[str, str]:
    """Coloured text of a line (from 1) to its colour."""
    block = view.document().findBlockByNumber(line - 1)
    units = block.text().encode("utf-16-le")
    return {
        units[2 * r.start : 2 * (r.start + r.length)].decode("utf-16-le"): r.format.foreground().color().name()
        for r in block.layout().formats()
    }


def _assert_marked(view: SourceView, line: int) -> None:
    (mark,) = view.extraSelections()
    assert view.line == line and mark.cursor.blockNumber() == line - 1 == view.textCursor().blockNumber()
    assert mark.format.background().color() == QColor(theme.current().line_mark)
    assert not mark.format.hasProperty(mark.format.Property.ForegroundBrush)
    rect = view.cursorRect()
    assert rect.top() >= 0 and rect.bottom() <= view.viewport().height()


@pytest.mark.parametrize("moving", [False, True])
@pytest.mark.parametrize(("count", "line"), [(3, 2), (500, 250), (500, 499)])
def test_marked_line_is_in_view(
    view: SourceView, monkeypatch: pytest.MonkeyPatch, moving: bool, count: int, line: int
) -> None:
    monkeypatch.setattr(motion, "reduced", lambda: not moving)
    text = "".join(f"int v{i};\n" for i in range(count))
    view.show()
    view.show_source(text, "a.c", 1)
    view.show_source(text, "a.c", line)
    if moving and line > 100:
        assert view.verticalScrollBar().value() < line - 10  # still on the way
        QTest.qWait(theme.MOTION["normal"] + 150)
    _assert_marked(view, line)


def test_a_running_movement_does_not_carry_on_over_another_file(
    view: SourceView, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(motion, "reduced", lambda: False)
    view.show()
    view.show_source("x\n" * 500, "a.c", 1)
    view.show_source("x\n" * 500, "a.c", 400)
    view.show_source("y\n" * 500, "b.c")
    QTest.qWait(theme.MOTION["normal"] + 150)
    assert view.verticalScrollBar().value() == 0


def test_shown_after_loading_while_hidden(view: SourceView) -> None:
    view.show_source("x\n" * 300, "a.c", 200)
    view.show()
    _assert_marked(view, 200)


def test_column_and_missing_line(view: SourceView) -> None:
    view.show_source(CODE, "a.c", 6, 2)
    assert view.textCursor().positionInBlock() == 1  # after the tab
    view.show_source(CODE, "a.c", 5, 14)
    assert view.textCursor().positionInBlock() == 14  # 13 characters, one of them two UTF-16 units
    view.show_source(CODE, "a.c", 99)
    assert view.line == 0 and view.extraSelections() == [] and view.path == "a.c"


def test_colours_follow_tokens_and_scheme(app: QApplication, view: SourceView) -> None:
    view.show_source(CODE, "a.c", 4)
    for scheme in ("dark", "light"):
        theme.apply(app, scheme)
        p = theme.current()
        assert _colours(view, 3) == {"/* first": p.muted}
        assert _colours(view, 4) == {"   second */": p.muted}
        line = _colours(view, 5)
        assert line["static"] == line["int"] == line["return"] == p.accent
        assert line["1"] == p.timeout and line['"s"'] == p.pass_
        assert view.extraSelections()[0].format.background().color() == QColor(p.line_mark)


def test_yaml_is_coloured_other_files_are_not(view: SourceView) -> None:
    view.show_source("key: 1  # note\n", "x/.project")
    assert _colours(view, 1)["key"] == theme.current().accent
    view.show_source("int x;\n", "a.txt")
    assert _colours(view, 1) == {}


def test_no_colours_above_the_limit_or_without_pygments(view: SourceView, monkeypatch: pytest.MonkeyPatch) -> None:
    view.show_source("int x;\n" * (LIMIT // 7 + 1), "a.c", 1)
    assert _colours(view, 1) == {}
    monkeypatch.setitem(sys.modules, "pygments.lexers.c_cpp", None)
    view.show_source("int x;\n", "b.c", 1)
    assert _colours(view, 1) == {} and view.line == 1


def test_message_has_no_gutter(view: SourceView) -> None:
    view.show()
    view.show_source("int x;\n", "a.c", 1)
    assert view.viewportMargins().left() > 0 and view._gutter.isVisible()
    view.show_message("int nothing to show")
    assert view.viewportMargins().left() == 0 and not view._gutter.isVisible()
    assert (view.path, view.line, view.extraSelections(), _colours(view, 1)) == ("", 0, [], {})
    view.show_source("int x;\n", "a.c", 1)
    view.clear()
    assert view.toPlainText() == "" and view.viewportMargins().left() == 0 and view.path == ""


ROWS = [("host", "alpha", 9, 10), ("host", "beta", 1, 2), ("host", "empty", 0, 0)]


@pytest.fixture
def bars(app: QApplication) -> Iterator[CoverageBars]:
    theme.apply(app, "dark")
    widget = CoverageBars()
    widget.resize(500, 200)
    widget.show()
    widget.activateWindow()
    assert QTest.qWaitForWindowActive(widget)
    yield widget
    widget.close()


def test_bars_without_motion(bars: CoverageBars) -> None:
    bars.show_units(ROWS)
    assert [(r.unit, r.percent, r.fill) for r in bars.rows] == [("alpha", 90.0, 90.0), ("beta", 50.0, 50.0)]
    low = text_for("gui.bars.low")
    alpha, beta = (r.accessibleName() for r in bars.rows)
    assert low not in alpha and beta.endswith(low) and "50.0" in beta


def test_bars_grow_once(bars: CoverageBars, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(motion, "reduced", lambda: False)
    bars.show_units(ROWS)
    assert bars.rows[0].fill < 90
    QTest.qWait(theme.MOTION["emphasis"] + 150)
    assert [r.fill for r in bars.rows] == [90.0, 50.0]
    kept = bars.rows[0]
    bars.show_units(ROWS)
    assert bars.rows[0] is kept and kept.fill == 90.0
    bars.show_units([*ROWS, ("target", "alpha", 4, 5)])  # new set of rows: old ones do not grow again
    assert [r.fill for r in bars.rows[:2]] == [90.0, 50.0] and bars.rows[2].fill < 80
    assert bars.rows[2].accessibleName().startswith("alpha (target)")
    assert not bars.rows[2].low  # exactly LOW_COVERAGE is not low


def test_bars_choose_with_keys_and_mouse(bars: CoverageBars) -> None:
    bars.show_units(ROWS)
    got: list[tuple[str, str]] = []
    bars.chosen.connect(lambda environment, unit: got.append((environment, unit)))
    first, second = bars.rows
    first.setFocus()
    QTest.keyClick(first, Qt.Key.Key_Up)
    assert first.hasFocus()
    QTest.keyClick(first, Qt.Key.Key_Down)
    assert second.hasFocus()
    QTest.keyClick(second, Qt.Key.Key_Return)
    QTest.keyClick(second, Qt.Key.Key_Enter)
    QTest.keyClick(second, Qt.Key.Key_Space)
    QTest.mouseClick(first, Qt.MouseButton.LeftButton)
    assert got == [("host", "beta")] * 3 + [("host", "alpha")]


def test_focus_stays_on_a_row_when_the_set_changes(bars: CoverageBars) -> None:
    bars.show_units(ROWS)
    bars.rows[1].setFocus()
    bars.show_units([*ROWS, ("host", "gamma", 1, 1)])
    assert bars.rows[1].unit == "beta" and bars.rows[1].hasFocus()


def test_bars_without_data(bars: CoverageBars) -> None:
    bars.show_units(ROWS)
    bars.show_units([("host", "empty", 0, 0)])
    assert bars.rows == [] and bars._none.isVisible() and bars._none.text() == text_for("gui.bars.none")


def test_a_smaller_pane_keeps_the_marked_line_unless_the_user_scrolled_away(view: SourceView) -> None:
    view.resize(400, 600)
    view.show()
    view.show_source("int v;\n" * 500, "a.c", 250)
    view.resize(400, 80)
    _assert_marked(view, 250)
    view.resize(400, 600)
    view.verticalScrollBar().setValue(0)
    view.resize(400, 80)
    assert view.verticalScrollBar().value() == 0


def test_an_arrow_key_keeps_the_focused_bar_in_sight(app: QApplication) -> None:
    from ectt.gui.coveragepanel import CoveragePanel

    panel = CoveragePanel()
    panel.resize(900, 400)
    panel.bars.show_units([("host", f"u{i}.c", 1, 2) for i in range(30)])
    panel.show()
    panel.activateWindow()
    QTest.qWaitForWindowActive(panel)
    panel.bars.rows[0].setFocus()
    for row in panel.bars.rows[:25]:
        QTest.keyClick(row, Qt.Key.Key_Down)
    assert panel.bars.rows[25].hasFocus() and not panel.bars.rows[25].visibleRegion().isEmpty()
    panel.close()


def test_a_coverage_figure_is_rounded_down() -> None:
    from ectt.gui.coverage import percent

    assert [percent(*pair) for pair in ((2999, 3000), (7996, 10000), (3, 3), (1, 3), (0, 0))] == [
        "99.9", "79.9", "100.0", "33.3", ""
    ]


def test_a_form_feed_does_not_shift_the_source_of_the_coverage_table(
    app: QApplication, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from types import SimpleNamespace

    from ectt.gui.coveragepanel import CoveragePanel

    (tmp_path / "a.c").write_text("int a;\n\f\nint f(void)\n", encoding="utf-8")
    panel = CoveragePanel()
    panel._tree = SimpleNamespace(root=str(tmp_path))  # type: ignore[assignment]
    monkeypatch.setattr(panel.unit, "currentText", lambda: "a.c")
    assert panel._source_lines()[2] == "int f(void)"

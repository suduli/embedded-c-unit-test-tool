# verifies: TOOL-UIX-030, TOOL-UIX-340, TOOL-UIX-380
"""Every control can be named by a screen reader, reached with the keyboard, and seen at the smallest size."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QAbstractButton,
    QAbstractItemView,
    QApplication,
    QComboBox,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QWidget,
)

from ectt.gui import theme
from ectt.gui.window import MainWindow
from tests.gui.test_theme import _loaded_window


@pytest.fixture
def window(tmp_path: Path):  # type: ignore[no-untyped-def]
    app: Any = QApplication.instance()
    before = app.font(), app.palette(), app.styleSheet()
    theme.install(app)  # the sizes depend on the window's own fonts and padding
    made = _loaded_window(tmp_path)
    made.resize(1024, 640)
    made.show()
    QTest.qWaitForWindowExposed(made)
    yield made
    made.close()
    app.setFont(before[0])
    app.setPalette(before[1])
    app.setStyleSheet(before[2])


def _pages(window: MainWindow) -> list[QWidget]:
    return [tabs.widget(i) for tabs in (window.tabs, window.output_tabs) for i in range(tabs.count())]


def _ours(widget: QWidget) -> bool:
    """Not a part Qt makes for itself, such as a combo box's list or a tab bar's scroll arrow."""
    parent = widget.parentWidget()
    while parent is not None and not isinstance(parent, (QComboBox, QAbstractItemView)):
        parent = parent.parentWidget()
    return parent is None and not widget.objectName().startswith("qt_")


def test_every_control_has_a_name(window: MainWindow) -> None:
    labelled = {label.buddy() for label in window.findChildren(QLabel) if label.buddy() is not None}
    unnamed = []
    for kind in (QAbstractButton, QLineEdit, QComboBox, QPlainTextEdit, QAbstractItemView):
        for widget in window.findChildren(kind):
            named = widget.accessibleName() or (isinstance(widget, QAbstractButton) and widget.text())
            if _ours(widget) and not named and widget not in labelled:
                unnamed.append(f"{type(widget.parent()).__name__} > {type(widget).__name__} {widget.objectName()}")
    assert unnamed == []


def test_no_button_is_cut_off_at_the_smallest_size(window: MainWindow) -> None:
    assert (window.minimumWidth(), window.minimumHeight()) == (1024, 640)
    for page in _pages(window):
        window._show(page)
        QTest.qWait(10)
        assert (window.width(), window.height()) == (1024, 640), f"{type(page).__name__} forces the window to grow"
        for button in window.findChildren(QAbstractButton):
            if not button.isVisible() or not _ours(button) or not button.text() or _scrolls(button):
                continue
            corner = button.mapTo(window, QPoint(button.width(), button.height()))
            assert corner.x() <= window.width() and corner.y() <= window.height(), (type(page).__name__, button.text())
            assert button.width() >= button.minimumSizeHint().width(), (type(page).__name__, button.text())


def _scrolls(widget: QWidget) -> bool:
    parent = widget.parentWidget()
    while parent is not None:
        if parent.metaObject().className() == "QScrollArea":
            return True
        parent = parent.parentWidget()
    return False


def test_the_tab_key_reaches_the_main_controls(window: MainWindow) -> None:
    window._show(window.run_view)
    window.tree.run_button.setEnabled(True)
    window.run_view.set_can_run(True)
    reached: set[QWidget] = set()
    widget = start = window.nextInFocusChain()
    while True:
        if widget.focusPolicy() & Qt.FocusPolicy.TabFocus and widget.isVisible() and widget.isEnabled():
            reached.add(widget)
        widget = widget.nextInFocusChain()
        if widget is start:
            break
    run = window.toolbar.widgetForAction(window.actions_by_name["run"])
    for wanted in (run, window.tree.match, window.tree.view, window.tree.run_button, window.run_view.run_button,
                   window.results.table, window.results.failures_only):
        assert wanted in reached, wanted


def test_the_tab_key_leaves_a_table(window: MainWindow) -> None:
    for page in (window.results, window.coverage, window.build):
        window._show(page)
        window.activateWindow()
        page.table.setRowCount(max(page.table.rowCount(), 2))  # an empty table lets go of the key in any case
        page.table.setCurrentCell(0, 0)
        page.table.setFocus()
        assert page.table.hasFocus()
        QTest.keyClick(page.table, Qt.Key.Key_Tab)
        assert not page.table.hasFocus(), type(page).__name__


def test_main_buttons_are_tall_enough_to_hit(window: MainWindow) -> None:
    for page in _pages(window):
        window._show(page)
        for button in window.findChildren(QAbstractButton):
            if button.isVisible() and button.property("primary") and button.inherits("QPushButton"):
                assert button.height() >= theme.TARGET, (type(page).__name__, button.text())

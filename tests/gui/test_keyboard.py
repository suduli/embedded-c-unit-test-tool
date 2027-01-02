# verifies: TOOL-UIX-380
"""The path from scope to report with the keyboard alone, and the Tab order of every panel."""

from __future__ import annotations

import io
import json
import shutil
import time
from pathlib import Path

import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import Qt
from PySide6.QtGui import QDesktopServices
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFileDialog, QWidget

from ectt.cli.dispatch import run
from ectt.gui.environments import EnvironmentForm
from ectt.gui.window import MainWindow
from ectt.tcm.datacases import (
    DataDrivenTestCase,
    TestCaseExpected,
    TestCaseInputs,
    TestCasesFile,
    refresh_digest,
    save_test_cases_file,
)

CTRL = Qt.KeyboardModifier.ControlModifier
UNITS = ("src/calc.c", "src/other.c")

needs_gcc = pytest.mark.skipif(shutil.which("gcc") is None or shutil.which("gcov") is None, reason="needs gcc and gcov")


def _wait(done, seconds: float = 120) -> None:  # type: ignore[no-untyped-def]
    deadline = time.monotonic() + seconds
    while not done():
        assert time.monotonic() < deadline
        QApplication.processEvents()
        time.sleep(0.02)


def _press(key: Qt.Key, modifier: Qt.KeyboardModifier = Qt.KeyboardModifier.NoModifier) -> None:
    """A key goes to whatever has the focus, as from a keyboard."""
    QTest.keyClick(QApplication.focusWidget(), key, modifier)
    QApplication.processEvents()


def _tab_to(wanted: QWidget) -> None:
    for _ in range(100):
        if QApplication.focusWidget() is wanted:
            return
        _press(Qt.Key.Key_Tab)
    raise AssertionError(f"Tab does not reach {wanted.accessibleName() or wanted}")


def _shown(window: MainWindow) -> None:
    window.resize(1280, 800)
    window.show()
    window.activateWindow()
    assert QTest.qWaitForWindowActive(window)


@needs_gcc
def test_scope_run_and_report_with_the_keyboard_alone(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = tmp_path / "p"
    (root / "src").mkdir(parents=True)
    (root / UNITS[0]).write_text("int add(int a, int b)\n{\n    return a + b;\n}\n", encoding="utf-8")
    (root / UNITS[1]).write_text("int one(void)\n{\n    return 1;\n}\n", encoding="utf-8")
    compdb = [{"directory": str(root), "file": unit, "arguments": ["gcc", "-c", unit]} for unit in UNITS]
    (tmp_path / "compile_commands.json").write_text(json.dumps(compdb), encoding="utf-8")
    err = io.StringIO()
    code = run(["analyze", "--compdb", str(tmp_path / "compile_commands.json"), "--root", str(root),
                "--output", str(tmp_path / "ana"), "--system-headers-from", "gcc"], stdout=io.StringIO(), stderr=err)
    assert code == 0, err.getvalue()
    analysis = str(tmp_path / "ana" / "analysis.json")
    window = MainWindow()
    assert window.project.create_project(str(root))
    assert window.project.save_environment(EnvironmentForm(name="host", sources_text=UNITS[0], coverage="line"), existing=False)
    case = refresh_digest(DataDrivenTestCase(
        case_id="c.1", unit=UNITS[0], function="add", inputs=TestCaseInputs(parameters={"a": "1", "b": "2"}),
        expected=TestCaseExpected(return_value="3"), stubs=(), content_digest="",
    ))
    (root / "tests").mkdir(exist_ok=True)
    save_test_cases_file(TestCasesFile("1", (case,)), root / "tests" / "calc.tests")
    assert window.tree.load()
    opened: list[str] = []
    monkeypatch.setattr(QDesktopServices, "openUrl", lambda url: opened.append(url.toLocalFile()) or True)
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a: (analysis, ""))
    _shown(window)

    # Scope: go to the work area's tabs, pick Scope, choose the analysis, tick both units, name it, save.
    _press(Qt.Key.Key_2, CTRL)
    while window.tabs.currentWidget() is not window.scope:
        _press(Qt.Key.Key_Right)
    choose = window.scope.findChild(QWidget, "scope-choose")
    _tab_to(choose)
    _press(Qt.Key.Key_Space)
    _tab_to(window.scope.units)
    _press(Qt.Key.Key_Home)
    _press(Qt.Key.Key_Space)
    _press(Qt.Key.Key_Down)
    _press(Qt.Key.Key_Space)
    window.scope.name.clearFocus()
    _press(Qt.Key.Key_2, CTRL)
    _tab_to(window.scope.name)
    for key in (Qt.Key.Key_A, Qt.Key.Key_B):
        _press(key)
    _tab_to(window.scope.save_button)
    _press(Qt.Key.Key_Space)
    assert "ab" in window.scope.status.text()

    # Run: the analysis chosen on Scope is in the run settings, which Tab reaches; then F5.
    assert window.tree.wait_loaded()
    _press(Qt.Key.Key_1, CTRL)
    _tab_to(window.tree.lower_tabs.tabBar())
    _press(Qt.Key.Key_Right)
    _press(Qt.Key.Key_Right)
    _tab_to(window.tree.analysis)
    assert window.tree.analysis.text() == analysis
    _press(Qt.Key.Key_F5)
    assert window.tree.running
    _wait(lambda: not window.tree.running and not window.tree.loading)

    # Report.
    _press(Qt.Key.Key_F9)
    _wait(lambda: window._process is None)
    assert len(opened) == 1 and Path(opened[0]).is_file(), window.tree.console.toPlainText()
    window.close()


def test_every_panel_is_walked_by_tab_in_reading_order() -> None:
    window = MainWindow()
    _shown(window)
    build, tree, scope = window.build, window.tree, window.scope
    orders = [
        (scope, [scope.findChild(QWidget, "scope-choose"), scope.name, scope.save_button, scope.units, scope.preview]),
        (window.project, [window.project.buttons["new_project"], window.project.buttons["open_project"],
                          window.project.environments]),
        (build, [*build.fields.values(), build.build_button, build.cancel_button, build.table, build.source, build.output]),
        (window.coverage, [window.coverage.environment, window.coverage.unit, window.coverage.table,
                           window.coverage.generate, window.coverage.report]),
        (window.results, [window.results.failures_only, window.results.table]),
        (tree, [tree.match, tree.load_button, tree.status, tree.below, tree.view, tree.lower_tabs.tabBar(),
                tree.details, tree.run_button, tree.cancel_button, tree.open_button, tree.edit_button,
                tree.report_button]),
    ]
    for page, wanted in orders:
        chain, widget = [], page.nextInFocusChain()
        while widget is not page:
            if widget in wanted:
                chain.append(widget)
            widget = widget.nextInFocusChain()
        start = chain.index(wanted[0])  # the chain is a ring
        assert chain[start:] + chain[:start] == wanted, type(page).__name__


def test_the_report_key_is_listed_and_named_in_the_tool_tip() -> None:
    window = MainWindow()
    action = window.actions_by_name["generate_report"]
    assert action.shortcut().toString() == "F9" and "F9" in action.toolTip()
    window.close()

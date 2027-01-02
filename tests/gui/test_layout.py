# verifies: TOOL-UIX-030, TOOL-UIX-110, TOOL-UIX-130, TOOL-UIX-210, TOOL-UIX-240, TOOL-UIX-380
"""The Workbench: where the panels are, the shortcuts, and how runs and builds are told to the user."""

from __future__ import annotations

from pathlib import Path

import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import Qt
from PySide6.QtGui import QStandardItem
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QTreeView

from ectt.bld.diagnostics import BuildDiagnostic
from ectt.gui import motion, settings, theme
from ectt.gui.build import BuildReport
from ectt.gui.feedback import MessageLabel
from ectt.gui.results import FinishedTest, RunOutcome
from ectt.gui.window import MainWindow
from tests.gui.test_theme import _loaded_window

NONE = {"pass": 0, "fail": 0, "error": 0, "timeout": 0, "not_run": 0}


@pytest.fixture(scope="module")
def app() -> QApplication:
    return QApplication.instance() or QApplication([])  # type: ignore[return-value]


@pytest.fixture
def window(app: QApplication, tmp_path: Path):  # type: ignore[no-untyped-def]
    made = _loaded_window(tmp_path)
    made.show()
    QTest.qWaitForWindowExposed(made)
    yield made
    made.close()


def test_every_panel_has_a_place_and_can_be_shown(window: MainWindow) -> None:
    for panel in (window.start_page, window.run_view, window.project, window.scope, window.build, window.editor,
                  window.coverage, window.results, window.console_pane):
        window._show(panel)
        assert panel.isVisible(), type(panel).__name__
    assert window.tree.isVisible() and window.output_tabs.isVisible()


def test_opening_a_project_loads_its_tree_and_closing_it_clears_it(window: MainWindow) -> None:
    assert window.tree.tree is not None and window.results.rows
    window.project.close_project()
    assert window.tree.tree is None and not window.results.rows
    assert window.start_page.cards["project"].current
    assert not window.actions_by_name["run"].isEnabled()


@pytest.mark.parametrize(
    ("key", "modifier", "name"),
    [
        (Qt.Key.Key_F5, Qt.KeyboardModifier.NoModifier, "run"),
        (Qt.Key.Key_F5, Qt.KeyboardModifier.ShiftModifier, "cancel"),
        (Qt.Key.Key_F7, Qt.KeyboardModifier.NoModifier, "build"),
        (Qt.Key.Key_F9, Qt.KeyboardModifier.NoModifier, "generate_report"),
        (Qt.Key.Key_F8, Qt.KeyboardModifier.NoModifier, "next_problem"),
        (Qt.Key.Key_F8, Qt.KeyboardModifier.ShiftModifier, "previous_problem"),
        (Qt.Key.Key_1, Qt.KeyboardModifier.ControlModifier, "focus_tree"),
        (Qt.Key.Key_2, Qt.KeyboardModifier.ControlModifier, "focus_work"),
        (Qt.Key.Key_3, Qt.KeyboardModifier.ControlModifier, "focus_output"),
        (Qt.Key.Key_F, Qt.KeyboardModifier.ControlModifier, "search"),
        (Qt.Key.Key_Home, Qt.KeyboardModifier.AltModifier, "home"),
        (Qt.Key.Key_O, Qt.KeyboardModifier.ControlModifier, "open"),
        (Qt.Key.Key_F1, Qt.KeyboardModifier.NoModifier, "shortcuts"),
    ],
)
def test_each_shortcut_triggers_its_action(
    window: MainWindow, key: Qt.Key, modifier: Qt.KeyboardModifier, name: str
) -> None:
    action, seen = window.actions_by_name[name], []
    action.triggered.disconnect()
    action.setEnabled(True)
    action.triggered.connect(lambda *_: seen.append(name))
    window.activateWindow()
    QTest.keyClick(window, key, modifier)
    assert seen == [name]


def test_the_shortcut_test_covers_every_key() -> None:
    from ectt.gui.window import _KEYS

    (cases,) = [m for m in test_each_shortcut_triggers_its_action.pytestmark if m.name == "parametrize"]
    assert {name for _key, _modifier, name in cases.args[1]} == set(_KEYS)


def test_control_home_stays_with_the_table(window: MainWindow) -> None:
    window._show(window.build)
    window.results.table.setFocus()
    window.results.table.setCurrentCell(1, 0)
    QTest.keyClick(window.results.table, Qt.Key.Key_Home, Qt.KeyboardModifier.ControlModifier)
    assert window.results.table.currentRow() == 0 and window.tabs.currentWidget() is window.build


def test_focus_shortcuts_reach_the_three_regions(window: MainWindow) -> None:
    window.activateWindow()
    window.docks["tree"].close()
    window._focus_tree()
    assert window.docks["tree"].isVisible() and window.focusWidget() is window.tree.view
    window._focus_search()
    assert window.focusWidget() is window.tree.match
    window._focus_output()
    assert window.focusWidget() is window.output_tabs.tabBar()
    window._focus_work()
    assert window.focusWidget() is window.tabs.tabBar()


def test_the_shortcuts_dialog_lists_every_key(window: MainWindow) -> None:
    from PySide6.QtWidgets import QTableWidget

    dialog = window.shortcuts_dialog()
    table = dialog.findChild(QTableWidget)
    listed = {table.item(row, 1).text(): table.item(row, 0).text() for row in range(table.rowCount())}
    for action in window.actions_by_name.values():
        if not action.shortcut().isEmpty():
            assert listed[action.text()]
    dialog.close()


def test_a_closed_dock_comes_back_from_the_view_menu_and_from_reset(window: MainWindow) -> None:
    for dock in window.docks.values():
        dock.close()
        assert not dock.isVisible()
        dock.toggleViewAction().trigger()
        assert dock.isVisible()
        dock.close()
    window.reset_layout()
    assert all(dock.isVisible() for dock in window.docks.values())


def test_the_layout_is_kept_and_a_broken_one_falls_back(app: QApplication) -> None:
    first = MainWindow()
    first.show()
    first.docks["output"].close()
    first.close()
    second = MainWindow()
    second.show()
    assert not second.docks["output"].isVisible() and second.docks["tree"].isVisible()
    second.close()
    for broken in (b"nonsense", "text", 7):
        settings.store().setValue("layout/state", broken)
        settings.store().setValue("layout/geometry", broken)
        third = MainWindow()
        third.show()
        assert third.docks["output"].isVisible() and third.docks["tree"].isVisible(), broken
        third.docks["output"].show()
        settings.store().clear()
        settings.store().setValue("all_tools", "true")
        third.close()


def test_the_view_menu_sets_and_keeps_theme_and_motion(app: QApplication, monkeypatch: pytest.MonkeyPatch) -> None:
    window = MainWindow()
    window._set_theme("light")
    assert theme.current() is theme.LIGHT and theme.preference() == "light"
    window._toggle_theme()
    assert theme.current() is theme.DARK
    assert [a.data() for a in window._themes.actions() if a.isChecked()] == ["dark"]
    monkeypatch.delenv("ECTT_REDUCE_MOTION")
    monkeypatch.setattr(motion, "_system_animates", lambda: True)
    window.actions_by_name["motion"].setChecked(True)
    assert motion.reduced()
    window.actions_by_name["motion"].setChecked(False)
    assert not motion.reduced()
    window.close()


def test_a_run_is_followed_from_start_to_a_message_that_leads_to_the_failure(window: MainWindow) -> None:
    window.tree.run_started.emit(2)
    assert window.tabs.currentWidget() is window.run_view and window.chip.state == "building"
    window.tree.progressed.emit(1, 2, "c.2")
    assert window.chip.state == "running" and "1" in window.chip.text() and window.run_bar.value() == 1
    row = window.results.rows[-1]
    window.tree.test_finished.emit(FinishedTest(row.environment, row.unit, row.test, "fail"))
    window.tree.run_finished.emit(RunOutcome({**NONE, "pass": 1, "fail": 1}, 2, 5.34))
    assert window.chip.state == "failed" and window.run_bar.isHidden()
    (toast,) = window.toasts.toasts
    assert "1 passed, 1 failed in 5.3 s" in window.said.text()
    from PySide6.QtWidgets import QPushButton

    button = next(b for b in toast.findChildren(QPushButton) if b.text() == "Show failures")
    window._show(window.console_pane)
    button.click()
    assert window.output_tabs.currentWidget() is window.results
    assert window.results.rows[window.results.table.currentRow()].outcome == "fail"
    assert window.results.expected.text() == "Expected 1" and window.results.actual.text() == "Actual 2"
    # The live feed leads to the same row.
    window.results.table.setCurrentCell(0, 0)
    window.run_view.result_chosen.emit(FinishedTest(row.environment, row.unit, row.test, "fail"))
    assert window.results.rows[window.results.table.currentRow()] == row


@pytest.mark.parametrize(
    ("outcome", "state", "words"),
    [
        (RunOutcome({**NONE, "pass": 2}, 2, 1.0), "finished", "All tests passed"),
        (RunOutcome({**NONE, "pass": 1}, 2, 1.0, cancelled=True), "cancelled", "Run cancelled"),
        (RunOutcome({**NONE, "pass": 1}, 2, 1.0, unrun=("src/io.c",)), "failed", "src/io.c"),
        (RunOutcome(NONE, 2, 1.0, unrun=("src/io.c",)), "failed", "did not run"),
        (RunOutcome({**NONE, "timeout": 2}, 2, 1.0), "failed", "2 timed out"),
        (RunOutcome({**NONE, "pass": 2}, 2, 1.0, unrun=("src/untested.c",)), "unrun", "src/untested.c"),
        (RunOutcome({**NONE, "pass": 2}, 2, 1.0, unread=("tests/io.tests",)), "unread", "tests/io.tests"),
        (RunOutcome({**NONE, "pass": 1, "fail": 1}, 2, 1.0, unread=("tests/io.tests",)), "failed", "tests/io.tests"),
    ],
)
def test_every_ending_of_a_run_is_told_and_only_a_clean_one_is_a_success(
    window: MainWindow, outcome: RunOutcome, state: str, words: str
) -> None:
    window.tree.run_started.emit(2)
    window.tree.run_finished.emit(outcome)
    assert window.chip.state == state and words in window.said.text()


def _case_run(window: MainWindow, root: Path, *, name: str) -> None:
    """End a run of one passing test the way the panel does: load, then tell."""
    window.tree.run_started.emit(1)
    window.tree.test_finished.emit(FinishedTest("host", "src/calc.c", "c.1", "pass"))
    window.project.create_project(str(root), name)


def test_a_run_that_ends_in_another_project_is_not_shown_as_its_result(window: MainWindow, tmp_path: Path) -> None:
    before = window.project.session.name
    _case_run(window, tmp_path / "other", name="other")
    window.tree.run_finished.emit(RunOutcome({**NONE, "pass": 1}, 1, 1.0))
    assert window.said.text().startswith(f"Run of {before} ended") and window.chip.state == "idle"
    assert window.run_view.tiles["pass"].text() == "0" and window.run_view.feed_model.rowCount() == 0


def test_a_refused_unit_keeps_a_run_from_being_a_success(
    window: MainWindow, monkeypatch: pytest.MonkeyPatch
) -> None:
    from ectt.gui import treepanel
    from ectt.gui.treemodel import RunUnit

    good, bad = RunUnit("host", "a.c", (), (), 2), RunUnit("host", "b.c", (), (), 3)
    monkeypatch.setattr(treepanel, "plan_runs", lambda _tree, _ids: ([good, bad], ""))
    monkeypatch.setattr(
        RunUnit, "commands", lambda self, *_: ([["x"]], "") if self.unit == "a.c" else ([], "b.c: no harness")
    )
    monkeypatch.setattr(window.tree, "_next", lambda: None)  # no command is started
    ended: list[RunOutcome] = []
    window.tree.run_finished.connect(ended.append)
    window.tree.run_all()
    assert any("no harness" in toast.text.text() for toast in window.toasts.toasts)  # not cleared by the start
    window.tree.progress.counts["pass"] = 2
    window.tree._finish_run()
    window.tree.wait_loaded()
    assert ended[0].total == 5 and "b.c" in ended[0].unrun and not ended[0].clean
    assert window.chip.state == "failed"


def test_a_build_whose_tests_do_not_pass_is_no_success(window: MainWindow) -> None:
    from PySide6.QtCore import QProcess

    endings: list[str] = []
    window.build.build_finished.connect(lambda ending, _seconds: endings.append(ending))
    for outcome in ("failed", "incomplete", "pass"):
        window.build._process = QProcess(window.build)
        window.build.show_result = (  # type: ignore[method-assign]
            lambda *_a, o=outcome, **_k: setattr(window.build, "report", BuildReport(o, (), ()))
        )
        window._build_started()
        window.build._finished(0, QProcess.ExitStatus.NormalExit)
        if outcome != "pass":
            assert "did not pass" in window.said.text() and outcome in window.said.text()
            assert window.chip.state == "build_tests_failed"
            assert window.start_page.cards["build"].state == "attention"
    assert endings == ["tests_failed", "tests_failed", "done"] and window.chip.state == "build_done"


def test_another_project_does_not_inherit_the_last_build(window: MainWindow, tmp_path: Path) -> None:
    window._build_started()
    window._build_ended("done", 1.0)
    assert window._finished_build == "done"
    window.project.create_project(str(tmp_path / "other"), "other")
    assert window._finished_build == ""
    window._build_ended("refused", 1.0)  # it was started in the project before
    assert window._finished_build == ""


def test_a_new_environment_is_in_the_tree_at_once_and_a_tick_loads_nothing(
    window: MainWindow, monkeypatch: pytest.MonkeyPatch
) -> None:
    loads: list[int] = []
    monkeypatch.setattr(window.tree, "load_async", lambda *_: loads.append(1))
    window.project.changed.emit()
    assert not loads
    window.project.entries = [*window.project.entries, {"name": "new", "environment": {}, "problem": ""}]
    window.project.changed.emit()
    assert loads == [1]


def test_the_feed_opens_no_old_result_during_a_run(window: MainWindow, monkeypatch: pytest.MonkeyPatch) -> None:
    row = window.results.rows[-1]
    window.output_tabs.setCurrentWidget(window.console_pane)
    monkeypatch.setattr(type(window.tree), "running", property(lambda _self: True))
    window.run_view.result_chosen.emit(FinishedTest(row.environment, row.unit, row.test, "fail"))
    assert window.output_tabs.currentWidget() is window.console_pane and row.test in window.said.text()
    monkeypatch.undo()
    window.run_view.result_chosen.emit(FinishedTest(row.environment, row.unit, "gone", "fail"))
    assert "gone" in window.said.text() and not window.results.table.selectedItems()


def test_progress_does_not_walk_the_tree_for_every_line(window: MainWindow, monkeypatch: pytest.MonkeyPatch) -> None:
    refreshed: list[int] = []
    real = window._refresh
    monkeypatch.setattr(type(window.tree), "running", property(lambda _self: True))
    monkeypatch.setattr(window, "_refresh", lambda: (refreshed.append(1), real()))
    window._run_started(5)
    for done in range(5):
        window._run_progressed(done, 5, "c.1")
    assert refreshed == [1] and not window.actions_by_name["run"].isEnabled()


def test_a_failed_build_names_the_place_and_opens_it(window: MainWindow, tmp_path: Path) -> None:
    (tmp_path / "bad.c").write_text("int f(void)\n{\n    return x;\n}\n", encoding="utf-8")
    window.build._root = str(tmp_path)
    window.build.report = BuildReport(
        "build_failed",
        (BuildDiagnostic("bad.c", 1, 1, "warning", "w"), BuildDiagnostic("", 0, 0, "error", "no place"),
         BuildDiagnostic("bad.c", 3, 12, "error", "x undeclared")), (),
    )
    for diagnostic in window.build.report.diagnostics:
        window.build._add_row(diagnostic)
    window.build.build_started.emit()
    window.build.build_finished.emit("failed", 1.0)
    assert "2 error(s)" in window.said.text() and "bad.c:3" in window.said.text()
    assert window.start_page.cards["build"].state == "attention"
    window.show_first_error()
    assert window.build.source.line == 3 and window.tabs.currentWidget() is window.build


def test_the_problem_keys_go_round_results_and_build_in_a_stable_order(window: MainWindow, tmp_path: Path) -> None:
    window.build._root = str(tmp_path)
    window.build.report = BuildReport("build_failed", (BuildDiagnostic("bad.c", 1, 1, "error", "e"), BuildDiagnostic("bad.c", 1, 1, "note", "n")), ())
    for diagnostic in window.build.report.diagnostics:
        window.build._add_row(diagnostic)
    found = window.problems()
    assert [kind for kind, _row in found] == ["results", "build"]
    visited = []
    for _ in range(3):
        window.step_problem(1)
        visited.append(window._last_problem)
    assert visited == [found[0], found[1], found[0]]
    window.step_problem(-1)
    assert window._last_problem == found[1]


def test_with_no_problem_the_keys_do_nothing(app: QApplication) -> None:
    window = MainWindow()
    window.step_problem(1)
    assert window._last_problem is None
    window.close()


def test_the_tree_shows_a_short_state_when_narrow_and_every_column_when_wide(window: MainWindow) -> None:
    tree = window.tree
    header = [tree.model.horizontalHeaderItem(c).text() for c in range(tree.model.columnCount())]
    state = header.index("State")
    window.resizeDocks([window.docks["tree"]], [380], Qt.Orientation.Horizontal)
    QTest.qWait(20)
    assert not tree.view.isColumnHidden(state) and tree.view.isColumnHidden(header.index("Pass"))
    assert tree.model.item(0, state).text() == "1/2"
    window.resize(2600, 900)
    window.resizeDocks([window.docks["tree"]], [1200], Qt.Orientation.Horizontal)
    QTest.qWait(20)
    assert not tree.view.isColumnHidden(header.index("Pass"))
    tree.show_tree()  # building the rows again keeps the choice
    assert not tree.view.isColumnHidden(header.index("Pass"))


def test_build_without_its_fields_opens_the_form(window: MainWindow) -> None:
    window._show(window.start_page)
    window.actions_by_name["build"].trigger()
    assert window.tabs.currentWidget() is window.build and not window.build.running


def test_each_step_of_the_start_page_opens_its_panel(window: MainWindow) -> None:
    for step, panel in (("project", window.project), ("scope", window.scope), ("build", window.build),
                        ("run", window.run_view), ("coverage", window.coverage)):
        window.start_page.step_chosen.emit(step)
        assert window.tabs.currentWidget() is panel


def _tall_tree(window: MainWindow) -> tuple[QTreeView, QStandardItem]:
    """A closed node with more rows than fit: opening it brings up the scroll bar, which narrows the tree."""
    window.tree._rebuilding = True
    node = QStandardItem("many")
    node.appendRows([QStandardItem(f"row {n}") for n in range(300)])
    window.tree.model.appendRow(node)
    window.tree._rebuilding = False
    QApplication.processEvents()
    return window.tree.view, node


def _state_in_view(view: QTreeView) -> bool:
    return view.columnWidth(0) + view.columnWidth(view.model().columnCount() - 1) <= view.viewport().width()


def test_the_state_column_is_in_view_once_the_window_is_shown(window: MainWindow) -> None:
    """The name column kept the width it was given before the window was laid out, and pushed the state out of sight."""
    window.tree.view.expandAll()
    QApplication.processEvents()
    assert _state_in_view(window.tree.view)


@pytest.mark.parametrize("dragged", [False, True])
def test_a_scroll_bar_moves_the_state_column_but_not_a_dragged_width(window: MainWindow, dragged: bool) -> None:
    view, node = _tall_tree(window)
    before = view.viewport().width()
    if dragged:
        view.setColumnWidth(0, 700)
    view.expand(node.index())
    QApplication.processEvents()
    assert view.viewport().width() < before  # the scroll bar is there
    assert view.columnWidth(0) == 700 if dragged else _state_in_view(view)


def test_a_long_project_path_does_not_widen_the_window(app: QApplication, tmp_path: Path) -> None:
    short, long = tmp_path / "p", tmp_path / ("p" * 60)
    widths, tips = [], []
    for folder in (short, long):
        folder.mkdir()
        made = _loaded_window(folder)
        widths.append(made.project.minimumSizeHint().width())
        tips.append(made.project.title.toolTip())
        made.close()
    assert widths[0] == widths[1]
    assert str(short) in tips[0] and str(long) in tips[1]  # the whole path is still there to read


def test_many_refused_units_fit_in_the_window_and_leave_the_status_bar_alone(window: MainWindow) -> None:
    window.resize(1280, 800)
    QApplication.processEvents()
    height = window.statusBar().height()
    names = [f"src/unit_{n}.c" for n in range(60)]
    window.tree.run_started.emit(61)
    window.tree.refused.emit("\n".join(f"{name}: no harness, so it cannot be built" for name in names))
    window.tree.run_finished.emit(RunOutcome({**NONE, "pass": 1}, 61, 1.0, unrun=tuple(names)))
    QApplication.processEvents()
    assert window.statusBar().height() == height
    assert len(window.toasts.toasts) == 2
    for toast in window.toasts.toasts:
        assert toast.y() >= 0 and "and 57 more" in toast.text.text() and names[0] in toast.text.text()


@pytest.mark.parametrize("tests", [0, 3])
def test_only_a_refused_unit_with_tests_counts_against_a_run(
    window: MainWindow, monkeypatch: pytest.MonkeyPatch, tests: int
) -> None:
    from ectt.gui import treepanel
    from ectt.gui.treemodel import RunUnit

    good, bad = RunUnit("host", "a.c", (), (), 2), RunUnit("host", "b.c", (), (), tests)
    planned = [good, bad]
    monkeypatch.setattr(treepanel, "plan_runs", lambda _tree, _ids: (planned, ""))
    monkeypatch.setattr(
        RunUnit, "commands", lambda self, *_: ([["x"]], "") if self.unit == "a.c" else ([], "b.c: no harness")
    )
    monkeypatch.setattr(window.tree, "_next", lambda: None)  # no command is started
    ended: list[RunOutcome] = []
    window.tree.run_finished.connect(ended.append)
    window.tree.run_all()
    assert len(window.toasts.toasts) == (1 if tests else 0)
    assert "b.c: no harness" in window.tree.console.toPlainText()  # told in any case
    window.tree.progress._reported = [2]
    window.tree.progress.counts["pass"] = 2
    window.tree._finish_run()
    window.tree.wait_loaded()
    assert ended[0].clean is (tests == 0) and window.chip.state == ("failed" if tests else "finished")
    # With nothing else to run, the reason is the answer.
    planned.remove(good)
    window.toasts.clear()
    window.tree.run_all()
    assert [toast.text.text() for toast in window.toasts.toasts] == ["b.c: no harness"]


def test_the_run_output_also_names_an_environment_that_cannot_run(
    window: MainWindow, monkeypatch: pytest.MonkeyPatch
) -> None:
    from ectt.gui import treepanel

    monkeypatch.setattr(treepanel, "plan_runs", lambda _tree, _ids: ([], "arm cannot be run here"))
    window.tree.run_all()
    assert "arm cannot be run here" in window.tree.console.toPlainText()
    assert "arm cannot be run here" in window.said.text()


@pytest.mark.parametrize("whole", [True, False])
def test_a_test_file_that_cannot_be_read_keeps_a_run_of_whole_units_from_being_a_success(
    window: MainWindow, monkeypatch: pytest.MonkeyPatch, whole: bool
) -> None:
    from ectt.gui.treemodel import RunUnit

    root = Path(window.project.session.root)
    (root / "tests").mkdir(exist_ok=True)
    (root / "tests" / "broken.tests").write_text("cases: [ {broken", encoding="utf-8")
    assert window.tree.load()
    monkeypatch.setattr(RunUnit, "commands", lambda _self, *_: ([["x"]], ""))
    monkeypatch.setattr(window.tree, "_next", lambda: None)  # no command is started
    ended: list[RunOutcome] = []
    window.tree.run_finished.connect(ended.append)
    case = next(n.id for n in window.tree.tree.node.walk() if n.kind == "case")
    window.tree._run([window.tree.tree.node.id if whole else case])
    progress = window.tree.progress
    progress._reported = list(progress._totals)
    progress.counts["pass"] = progress.total
    window.tree._finish_run()
    window.tree.wait_loaded()
    assert ended[0].unread == (("tests/broken.tests",) if whole else ()) and ended[0].clean is not whole
    assert ("YAML" in window.tree.console.toPlainText()) is whole


def test_another_project_does_not_inherit_the_state_and_messages(window: MainWindow, tmp_path: Path) -> None:
    window.tree.run_started.emit(2)
    window.tree.run_finished.emit(RunOutcome({**NONE, "pass": 1, "fail": 1}, 2, 1.0))
    assert window.chip.state == "failed" and window.toasts.toasts
    window.project.create_project(str(tmp_path / "other"), "other")
    assert window.chip.state == "idle" and not window.toasts.toasts


@pytest.mark.parametrize(("ending", "words"), [("done", "Build succeeded"), ("crashed", "did not run"), ("failed", "failed")])
def test_a_build_of_another_project_is_told_by_name(
    window: MainWindow, tmp_path: Path, ending: str, words: str
) -> None:
    before = window.project.session.name
    window._build_started()
    window.project.create_project(str(tmp_path / "other"), "other")
    window._build_ended(ending, 0.9)
    assert window.said.text().startswith(f"Build of {before} ended") and words in window.said.text()
    assert window.chip.state == "idle"


LONG_PATH = "C:\\" + "\\".join(["a_folder_name"] * 12) + "\\" + "x" * 80 + ".tests"


@pytest.mark.parametrize("path", [LONG_PATH, LONG_PATH.replace("\\", "/")], ids=["windows", "posix"])
def test_a_long_path_in_a_message_wraps_and_does_not_widen_the_window(window: MainWindow, path: str) -> None:
    text = f"{path}: cannot be read"
    labels = {
        "project": window.project.status, "scope": window.scope.status, "build": window.build.status,
        "tree": window.tree.message, "coverage": window.coverage.message, "summary": window.coverage.summary,
        "heading": window.editor.heading, "cases": window.editor.message,
    }
    for name, label in labels.items():
        label.setText("cannot be read")
        label.show()
        QApplication.processEvents()
        before = window.minimumSizeHint().width()
        label.setText(text)
        QApplication.processEvents()
        assert window.minimumSizeHint().width() == before, name
        assert label.minimumSizeHint().width() < 300, name
        assert label.text() == text, name
    toast = window.toasts.show("Cannot run", text, "fail", lasting=True)
    assert toast.text.minimumSizeHint().width() < toast.width() and toast.text.text() == text


def test_a_long_test_name_does_not_widen_the_tree_panel(window: MainWindow) -> None:
    before = window.tree.minimumSizeHint().width()
    window.tree.status_line.setText("Unit 1 of 2: " + "a_long_test_name_" * 20)
    assert window.tree.minimumSizeHint().width() == before


def test_a_message_label_keeps_short_text_and_a_given_name() -> None:
    label = MessageLabel("Project opened.")
    assert super(MessageLabel, label).text() == label.text() == label.accessibleName()
    label.setText(LONG_PATH)
    assert label.accessibleName() == LONG_PATH and "\u200b" in super(MessageLabel, label).text()
    label.setAccessibleName("Messages")
    label.setText("other")
    assert label.accessibleName() == "Messages"

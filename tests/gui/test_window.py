# implements: TOOL-UIX-030, TOOL-UIX-040
"""The application shell, driven without a display (offscreen Qt)."""

from __future__ import annotations

import json
import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QModelIndex, Qt
from PySide6.QtWidgets import QApplication, QCheckBox, QLineEdit

from ectt.api.catalogue import Argument, Catalogue, Operation
from ectt.gui.window import MainWindow


@pytest.fixture(scope="module")
def app() -> QApplication:
    return QApplication.instance() or QApplication(sys.argv[:1])  # type: ignore[return-value]


def _catalogue() -> Catalogue:
    catalogue = Catalogue()
    catalogue.register(
        Operation(
            name="demo",
            summary="Demo operation",
            cli_equivalent="ectt demo",
            arguments=(Argument("--source", required=True), Argument("--verbose", kind="flag")),
        )
    )
    return catalogue


def test_the_window_lists_the_catalogue_and_starts_with_nothing_runnable(app: QApplication) -> None:
    """verifies: TOOL-UIX-030 - a standalone window, no host application."""
    window = MainWindow(_catalogue())
    assert window.operations.count() == 1
    assert not window.run_button.isEnabled()


def test_picking_an_operation_shows_its_form_and_the_command_line(app: QApplication) -> None:
    """verifies: TOOL-UIX-040"""
    window = MainWindow(_catalogue())
    window.operations.setCurrentRow(0)
    assert window.summary.text() == "Demo operation"
    assert not window.run_button.isEnabled()
    fields = window._fields
    assert isinstance(fields["--source"], QLineEdit) and isinstance(fields["--verbose"], QCheckBox)
    fields["--source"].setText("a.c")
    fields["--verbose"].setChecked(True)
    assert window.command.text() == "ectt demo --source a.c --verbose"
    assert window.run_button.isEnabled()


def test_running_an_operation_shows_the_engine_output_and_exit_code(app: QApplication) -> None:
    """verifies: TOOL-UIX-040 - the console shows what a terminal would."""
    window = MainWindow()
    names = [window.operations.item(i).text() for i in range(window.operations.count())]
    assert "environment-check" in names
    window.operations.setCurrentRow(names.index("environment-check"))
    window.run_button.click()
    assert window._process is not None
    assert window._process.waitForFinished(60000)
    for _ in range(50):
        app.processEvents()
        if window._process is None:
            break
    text = window.console.toPlainText()
    assert "$ ectt environment-check" in text and "[exit code" in text


def test_the_project_tab_creates_edits_ticks_and_deletes(app: QApplication, tmp_path: Path) -> None:
    """verifies: TOOL-UIX-060, TOOL-UIX-070, TOOL-UIX-100 - the same steps as the commands, through the tab."""
    from PySide6.QtCore import Qt

    from ectt.gui.environments import EnvironmentForm

    window = MainWindow()
    panel = window.project
    assert not panel.buttons["add_env"].isEnabled()
    assert panel.create_project(str(tmp_path / "p"), "demo", ["src"])
    assert "demo" in panel.title.text() and panel.buttons["add_env"].isEnabled()
    assert panel.save_environment(EnvironmentForm(name="a.host", sources_text="src/a.c"), existing=False)
    assert panel.save_environment(EnvironmentForm(name="b.host", sources_text="src/a.c"), existing=False)
    assert panel.environments.count() == 2

    panel.environments.item(1).setCheckState(Qt.CheckState.Checked)
    assert panel.session.ticked == {"b.host"} and panel.check_selection()
    panel.environments.item(0).setCheckState(Qt.CheckState.Checked)
    assert panel.session.ticked == {"a.host", "b.host"}

    assert not panel.save_environment(EnvironmentForm(name="c", toolchain="tcc", sources_text="src/a.c"), existing=False)
    assert "unknown_toolchain" in panel.status.text()
    assert panel.delete_environment("a.host") and panel.environments.count() == 1

    panel.close_project()
    assert panel.environments.count() == 0 and not panel.buttons["add_env"].isEnabled()
    assert panel.open_project(str(tmp_path / "p")) and panel.environments.count() == 1


def test_the_environment_dialog_round_trips_its_form(app: QApplication) -> None:
    """verifies: TOOL-UIX-070 - sources or scope, and the four dropdowns."""
    from ectt.gui.environments import CHOICES, EnvironmentForm
    from ectt.gui.projectpanel import EnvironmentDialog

    form = EnvironmentForm(name="e", sources_text="src/a.c", toolchain="clang", target="embedded", coverage="mcdc", framework="cmocka")
    dialog = EnvironmentDialog(form, editing=True)
    assert dialog.form() == form and dialog.name.isReadOnly()
    assert [dialog.combos["toolchain"].itemText(i) for i in range(dialog.combos["toolchain"].count())] == list(CHOICES["toolchain"])


def test_the_scope_tab_previews_and_saves(app: QApplication, tmp_path: Path) -> None:
    """verifies: TOOL-UIX-080 - tick units, read the preview, save, all through the tab."""
    from PySide6.QtCore import Qt

    from tests.cli.test_scope_commands import _analysis

    window = MainWindow()
    panel = window.scope
    assert not panel.save_button.isEnabled() and "analyze" in panel.preview.toPlainText()
    assert window.project.create_project(str(tmp_path / "p"), "demo")
    assert panel.load_analysis(str(_analysis(tmp_path)))
    assert panel.units.count() == 2
    panel.units.item(0).setCheckState(Qt.CheckState.Checked)
    assert "Needs a stub (external) (2)" in panel.preview.toPlainText() and not panel.save_button.isEnabled()
    panel.name.setText("drv")
    panel.units.item(1).setCheckState(Qt.CheckState.Checked)
    assert "Needs a stub (external) (1)" in panel.preview.toPlainText() and panel.save_button.isEnabled()
    assert panel.save() and "drv" in panel.status.text()
    assert not panel.load_analysis(str(tmp_path / "missing.json"))


def test_save_follows_the_project_the_ticks_and_the_name(app: QApplication, tmp_path: Path) -> None:
    """verifies: TOOL-UIX-080 - opening a project after ticking enables Save, closing it disables it."""
    from PySide6.QtCore import Qt

    from tests.cli.test_scope_commands import _analysis

    window = MainWindow()
    panel = window.scope
    panel.load_analysis(str(_analysis(tmp_path)))
    for row in (0, 1):
        panel.units.item(row).setCheckState(Qt.CheckState.Checked)
    panel.name.setText("drv")
    assert not panel.save_button.isEnabled()
    window.project.create_project(str(tmp_path / "p"), "demo")
    window.tabs.setCurrentIndex(1)
    assert panel.save_button.isEnabled()
    panel.name.setText("  ")
    assert not panel.save_button.isEnabled()
    panel.name.setText("drv")
    window.project.close_project()
    window.tabs.setCurrentIndex(0)
    window.tabs.setCurrentIndex(1)
    assert not panel.save_button.isEnabled()


def test_the_build_tab_runs_shows_diagnostics_and_opens_the_line(app: QApplication, tmp_path: Path) -> None:
    """verifies: TOOL-UIX-090 - progress, then the diagnostics, navigable to the line, from a real build."""
    if shutil.which("gcc") is None:
        pytest.skip("needs gcc on PATH")
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "a.c").write_text("int f(void)\n{\n    return missing;\n}\n", encoding="utf-8")
    harness = tmp_path / "harness"
    harness.mkdir()
    (harness / "harness.c").write_text("void ectt_test_one(void) {}\n", encoding="utf-8")

    window = MainWindow()
    panel = window.build
    assert not panel.build_button.isEnabled()
    for name, value in (("--root", str(tmp_path)), ("--unit", "src/a.c"), ("--harness", str(harness)),
                        ("--output", str(tmp_path.parent / f"{tmp_path.name}-out"))):
        panel.fields[name].setText(value)
    assert panel.build_button.isEnabled()
    panel.start()
    assert panel.cancel_button.isEnabled() and not panel.build_button.isEnabled() and "Building" in panel.status.text()
    assert panel._process is not None and panel._process.waitForFinished(120000)
    for _ in range(50):
        app.processEvents()
        if panel._process is None:
            break
    assert panel.report is not None and panel.report.outcome == "build_failed", panel.output.toPlainText()
    errors = [i for i, d in enumerate(panel.report.diagnostics) if d.severity == "error"]
    assert errors and panel.table.rowCount() == len(panel.report.diagnostics)
    assert panel.open_diagnostic(errors[0])
    assert panel.source.textCursor().blockNumber() == 2
    assert panel.build_button.isEnabled() and not panel.cancel_button.isEnabled()
    assert not panel.open_diagnostic(99)


def test_the_build_tab_reports_a_refused_command_a_crash_and_a_cancel(app: QApplication, tmp_path: Path) -> None:
    """verifies: TOOL-UIX-090 - a command that does not run says so."""
    window = MainWindow()
    panel = window.build
    panel.show_result("", "ectt: error: no such file", 1)
    assert "did not run" in panel.status.text() and "no such file" in panel.output.toPlainText()
    panel.show_result("", "", -1073741819, crashed=True)
    assert "unexpectedly" in panel.status.text()
    panel.show_result("", "", 0, cancelled=True)
    assert panel.status.text() == "Cancelled."


def _start_operation(window: MainWindow, name: str, values: dict[str, str]) -> None:
    window.operations.setCurrentRow([window.operations.item(i).text() for i in range(window.operations.count())].index(name))
    for option, value in values.items():
        field = window._fields[option]
        assert isinstance(field, QLineEdit)
        field.setText(value)
    window.run_button.click()


def _alive(pid: int) -> bool:
    if sys.platform == "win32":
        listed = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True, check=False)
        return str(pid) in listed.stdout
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


@pytest.mark.parametrize("how", ["cancel", "close", "close-operations"])
def test_cancel_and_close_stop_the_running_test_too(app: QApplication, tmp_path: Path, how: str) -> None:
    """verifies: TOOL-UIX-090 - nothing the build started outlives it."""
    if shutil.which("gcc") is None:
        pytest.skip("needs gcc on PATH")
    root, harness, pid_file = tmp_path / "root", tmp_path / "harness", tmp_path / "pid"
    (root / "src").mkdir(parents=True)
    harness.mkdir()
    (root / "src" / "a.c").write_text("int a(void) { return 0; }\n", encoding="utf-8")
    (harness / "harness.c").write_text(
        "#include <stdio.h>\n#include <process.h>\n" if sys.platform == "win32" else "#include <stdio.h>\n#include <unistd.h>\n",
        encoding="utf-8",
    )
    with (harness / "harness.c").open("a", encoding="utf-8") as out:
        out.write(
            "void ectt_begin_test(const char *i) {} void ectt_end_test(void) {}\n"
            "void ectt_run_setup(void) {} void ectt_run_teardown(void) {}\n"
            "void ectt_test_hangs(void) {\n"
            f'    FILE *f = fopen("{pid_file.as_posix()}", "w"); fprintf(f, "%d\\n", (int)getpid()); fclose(f);\n'
            "    volatile int spin = 1; while (spin) {}\n}\n"
        )
    window = MainWindow()
    panel = window.build
    values = {"--root": str(root), "--unit": "src/a.c", "--harness": str(harness), "--output": str(tmp_path / "out"),
              "--timeout": "120"}
    if how == "close-operations":
        _start_operation(window, "build-run", values)
    else:
        for name, value in values.items():
            panel.fields[name].setText(value)
        panel.start()
    pid = 0
    try:
        deadline = time.monotonic() + 90
        while time.monotonic() < deadline and not (pid_file.exists() and pid_file.read_text().endswith("\n")):
            app.processEvents()
            time.sleep(0.05)
        assert pid_file.exists(), panel.output.toPlainText()
        pid = int(pid_file.read_text())
        assert _alive(pid)
        if how == "cancel":
            panel.cancel()
        else:
            window.close()
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline and (panel._process or window._process or _alive(pid)):
            app.processEvents()
            time.sleep(0.05)
        assert not _alive(pid)
        if how != "close-operations":
            assert panel.status.text() == "Cancelled."
    finally:
        if pid and _alive(pid):
            os.kill(pid, signal.SIGTERM)


def test_the_tree_tab_shows_filters_runs_and_reports(
    app: QApplication, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """verifies: TOOL-UIX-110, TOOL-UIX-130, TOOL-UIX-140"""
    from PySide6.QtWidgets import QFileDialog

    from tests.rep.test_tree import CALC, OTHER, UNIT, _case, _project

    window = MainWindow()
    panel = window.tree
    assert not panel.load() and "Project tab" in panel.message.text()
    _project(tmp_path, [_case("c.1", "add"), _case("c.2", "sub")], sources=(UNIT, OTHER))
    assert window.project.open_project(str(tmp_path))
    assert panel.load()

    def names() -> list[str]:
        found: list[str] = []

        def visit(parent: QModelIndex) -> None:
            for row in range(panel.model.rowCount(parent)):
                index = panel.model.index(row, 0, parent)
                found.append(index.data())
                visit(index)

        visit(QModelIndex())
        return found

    def select(node_id: str) -> None:
        for row in panel.model.findItems("", Qt.MatchFlag.MatchContains | Qt.MatchFlag.MatchRecursive):
            if row.data(Qt.ItemDataRole.UserRole) == node_id:
                panel.view.setCurrentIndex(row.index())
                return
        raise AssertionError(node_id)

    assert names()[:3] == ["Demo", "host", UNIT]
    select(f"{CALC}/fn:add")
    panel.match.setText("sub")
    assert "add" not in names() and "sub" in names()
    panel.match.clear()
    panel.below.setText("not a number")
    assert "add" in names()  # an unreadable threshold filters nothing
    panel.below.clear()

    select(CALC)
    assert panel.open_file() and f"/* {UNIT} */" in panel.details.toPlainText()
    target = tmp_path / "report.json"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_a: (str(target), "JSON"))
    assert panel.save_report() and f'"id": "{CALC}"' in target.read_text(encoding="utf-8")

    # No analysis file and no harness: nothing is started, and the reason is shown.
    panel.run()
    assert panel._process is None and "no harness" in panel.console.toPlainText()


@pytest.mark.parametrize("how", ["cancel", "close"])
def test_cancel_and_close_stop_a_tree_run(app: QApplication, tmp_path: Path, how: str) -> None:
    """verifies: TOOL-UIX-130 - nothing a run started outlives it."""
    from ectt.gui.treemodel import plan_runs
    from tests.rep.test_tree import CALC, UNIT, _case, _project

    _project(tmp_path, [_case("c.1", "add")])
    window = MainWindow()
    panel = window.tree
    assert window.project.open_project(str(tmp_path))
    assert panel.load() and panel.tree is not None
    runs, _why = plan_runs(panel.tree, CALC)
    assert [r.unit for r in runs] == [UNIT]
    panel._plan = [[["version"], ["version"]], [["version"]]]
    panel._queue, panel._cancelled = [], False
    panel._next()
    assert panel._process is not None
    if how == "cancel":
        panel.cancel()
    else:
        window.close()
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline and panel._process is not None:
        app.processEvents()
        time.sleep(0.02)
    assert panel._process is None and not panel._queue and not panel._plan
    assert panel.console.toPlainText().count("$ ") == 1


def test_a_tree_run_goes_through_every_step(app: QApplication, tmp_path: Path) -> None:
    """verifies: TOOL-UIX-130"""
    window = MainWindow()
    panel = window.tree
    panel._plan = [[["version"]], [["version"]]]
    panel._queue, panel._cancelled = [], False
    panel._next()
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline and "Run finished." not in panel.console.toPlainText():
        app.processEvents()
        time.sleep(0.02)
    assert panel.console.toPlainText().count("$ ectt version") == 2, panel.console.toPlainText()
    assert panel._process is None


@pytest.mark.parametrize("there", [True, False])
def test_a_refused_generation_builds_the_harness_that_is_there(app: QApplication, tmp_path: Path, there: bool) -> None:
    """verifies: TOOL-UIX-130"""
    if there:
        (tmp_path / "harness.c").write_text("", encoding="utf-8")
    window = MainWindow()
    panel = window.tree
    panel._plan = [[["generate-harness", "--nope"], ["build-run", "--harness", str(tmp_path)]]]
    panel._queue, panel._cancelled = [], False
    panel._next()
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline and "Run finished." not in panel.console.toPlainText():
        app.processEvents()
        time.sleep(0.02)
    assert panel.console.toPlainText().count("$ ") == (2 if there else 1), panel.console.toPlainText()


def test_the_results_tab_lists_failures_and_opens_them(app: QApplication, tmp_path: Path) -> None:
    """verifies: TOOL-UIX-220"""
    from ectt.exh.results import AssertionFailure, SourceLocation, finalize_result
    from ectt.rep.tree import unit_key
    from tests.rep.test_tree import UNIT, _case, _project, _record, _write_run

    cases = [_case("c.1", "add"), _case("c.2", "add")]
    project = _project(tmp_path, cases)
    (tmp_path / UNIT).write_text("/* one */\n/* two */\n/* three */\n", encoding="utf-8")
    failures = tuple(
        AssertionFailure("sum", "1", "2", SourceLocation(name, 3)) for name in ("calc.c", "gone.c")
    )
    failed = finalize_result("c.2", "fail", cases[1].content_digest, failures=failures)
    _write_run(project, unit_key(UNIT), [_record(cases[0], "pass"), failed])
    window = MainWindow()
    panel = window.results
    assert window.project.open_project(str(tmp_path))
    assert window.tree.load()

    assert panel.table.rowCount() == 3 and "1 passed, 1 failed" in panel.summary.text()
    panel.failures_only.setChecked(True)
    assert panel.table.rowCount() == 2  # one per failure
    panel.table.setCurrentCell(0, 0)
    assert panel.source.textCursor().blockNumber() == 2 and "three" in panel.source.toPlainText()
    assert window.tree.load() and panel.table.currentRow() == 0  # the selection survives a reload
    # A file that cannot be found is said to be missing, with what the test reported.
    panel.table.setCurrentCell(1, 0)
    assert "gone.c:3" in panel.source.toPlainText()
    assert not panel.open_row(1) and not panel.open_row(7)
    # A file that has gone since the tree was loaded is said to be gone.
    panel.table.setCurrentCell(0, 0)
    (tmp_path / UNIT).unlink()
    assert not panel.open_row(0) and "was not found" in panel.source.toPlainText()


def test_a_tree_selection_of_several_cases_is_run_together(app: QApplication, tmp_path: Path) -> None:
    """verifies: TOOL-UIX-210"""
    from PySide6.QtCore import QItemSelectionModel

    from tests.rep.test_tree import CALC, _case, _project

    _project(tmp_path, [_case("c.1", "add"), _case("c.2", "sub")])
    window = MainWindow()
    panel = window.tree
    assert window.project.open_project(str(tmp_path)) and panel.load()
    wanted = {f"{CALC}/fn:add", f"{CALC}/fn:sub"}
    flags = QItemSelectionModel.SelectionFlag.Select | QItemSelectionModel.SelectionFlag.Rows
    for row in panel.model.findItems("", Qt.MatchFlag.MatchContains | Qt.MatchFlag.MatchRecursive):
        if row.data(Qt.ItemDataRole.UserRole) in wanted:
            panel.view.selectionModel().select(row.index(), flags)
    assert set(panel.selected_ids()) == wanted
    panel.show_tree()  # a reload or filter keeps the selection
    assert set(panel.selected_ids()) == wanted
    # A row that is current but deselected stays deselected.
    flags = QItemSelectionModel.SelectionFlag.Deselect | QItemSelectionModel.SelectionFlag.Rows
    current = panel.view.currentIndex()
    if not current.isValid():
        current = panel.view.selectionModel().selectedRows(0)[0]
        panel.view.selectionModel().setCurrentIndex(current, QItemSelectionModel.SelectionFlag.NoUpdate)
    dropped = str(current.data(Qt.ItemDataRole.UserRole))
    panel.view.selectionModel().select(current, flags)
    assert set(panel.selected_ids()) == wanted - {dropped}
    panel.show_tree()
    assert set(panel.selected_ids()) == wanted - {dropped}


@pytest.mark.parametrize("how", ["finish", "cancel"])
def test_a_run_shows_progress_test_by_test(app: QApplication, tmp_path: Path, how: str) -> None:
    """verifies: TOOL-UIX-210 - visible progress, and cancel while a test is running."""
    if shutil.which("gcc") is None:
        pytest.skip("needs gcc on PATH")
    root, harness = tmp_path / "root", tmp_path / "harness"
    (root / "src").mkdir(parents=True)
    harness.mkdir()
    (root / "src" / "a.c").write_text("int a(void) { return 0; }\n", encoding="utf-8")
    pid_file = tmp_path / "pid"
    record = f'FILE *f = fopen("{pid_file.as_posix()}", "w"); fprintf(f, "%d\\n", (int)getpid()); fclose(f);'
    hang = record + " volatile int spin = 1; while (spin) {}" if how == "cancel" else ""
    process_header = "process.h" if sys.platform == "win32" else "unistd.h"
    (harness / "harness.c").write_text(
        f"#include <stdio.h>\n#include <{process_header}>\n"
        "void ectt_begin_test(const char *i) {} void ectt_end_test(void) {}\n"
        "void ectt_run_setup(void) {} void ectt_run_teardown(void) {}\n"
        f"void ectt_test_one(void) {{}}\nvoid ectt_test_two(void) {{ {hang} }}\n",
        encoding="utf-8",
    )
    window = MainWindow()
    panel = window.tree
    build = ["build-run", "--root", str(root), "--unit", "src/a.c", "--harness", str(harness),
             "--output", str(tmp_path / "out"), "--timeout", "120"]
    panel.start([[build]], [2])
    assert not panel.bar.isHidden()
    seen: list[str] = []
    deadline = time.monotonic() + 90
    wanted = "two" if how == "cancel" else "Run finished."
    while time.monotonic() < deadline and wanted not in panel.status_line.text():
        app.processEvents()
        if panel.status_line.text() not in seen:
            seen.append(panel.status_line.text())
        time.sleep(0.01)
    if how == "cancel":
        assert panel.progress is not None and (panel.progress.done, panel.progress.total) == (1, 2)
        assert panel.bar.value() == 1 and panel.bar.maximum() == 2
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline and not (pid_file.exists() and pid_file.read_text().endswith("\n")):
            time.sleep(0.02)
        pid = int(pid_file.read_text())
        assert _alive(pid)
        panel.cancel()
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline and panel._process is not None:
            app.processEvents()
            time.sleep(0.01)
        assert panel.status_line.text() == "Run cancelled."
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline and _alive(pid):
            time.sleep(0.05)
        assert not _alive(pid)  # the hanging test executable is gone, not only the engine
        journal = (tmp_path / "out" / "results.partial.jsonl").read_text(encoding="utf-8")
        assert [json.loads(line)["results"][0]["test_id"] for line in journal.splitlines()] == ["one"]
    else:
        assert panel.status_line.text() == "Run finished.", seen
    assert panel._process is None and panel.bar.isHidden() and "ectt_progress" not in panel.console.toPlainText()


def test_only_highlighted_rows_can_be_run(app: QApplication, tmp_path: Path) -> None:
    """verifies: TOOL-UIX-210 - a deselected or hidden test is not run."""
    from PySide6.QtTest import QTest

    from tests.rep.test_tree import CALC, _case, _project

    _project(tmp_path, [_case("c.1", "add"), _case("c.2", "sub")])
    window = MainWindow()
    panel = window.tree
    assert window.project.open_project(str(tmp_path)) and panel.load()
    window.resize(900, 600)
    window.tabs.setCurrentWidget(panel)
    window.show()
    panel.view.expandAll()
    app.processEvents()

    def click(name: str, modifier: Qt.KeyboardModifier = Qt.KeyboardModifier.NoModifier) -> None:
        (item,) = panel.model.findItems(name, Qt.MatchFlag.MatchRecursive)
        QTest.mouseClick(
            panel.view.viewport(), Qt.MouseButton.LeftButton, modifier, panel.view.visualRect(item.index()).center()
        )

    one, two = f"{CALC}/fn:add/case:c.1", f"{CALC}/fn:sub/case:c.2"
    click("c.1")
    assert panel.selected_ids() == [one] and panel.run_button.isEnabled()
    click("c.1", Qt.KeyboardModifier.ControlModifier)
    assert panel.selected_ids() == [] and not panel.run_button.isEnabled()
    panel.run()
    assert panel._process is None
    panel.show_tree()  # a reload does not select it again
    assert panel.selected_ids() == [] and not panel.run_button.isEnabled()
    assert panel.open_button.isEnabled()  # the current row can still be opened

    panel.view.expandAll()
    click("c.1")
    click("c.2", Qt.KeyboardModifier.ControlModifier)
    assert panel.selected_ids() == [one, two]
    panel.match.setText("c.2")  # hides c.1, which is then no longer selected
    assert panel.selected_ids() == [two]
    panel.match.clear()
    assert panel.selected_ids() == [two]
    window.close()


def test_a_result_stays_selected_when_its_line_moves(app: QApplication, tmp_path: Path) -> None:
    """verifies: TOOL-UIX-220"""
    from tests.rep.test_tree import _case, _project

    _project(tmp_path, [_case("c.1", "add"), _case("c.2", "add")])
    window = MainWindow()
    panel = window.results
    assert window.project.open_project(str(tmp_path)) and window.tree.load()
    panel.table.setCurrentCell(1, 0)
    before = panel.rows[1].line
    cases = tmp_path / "tests" / "calc.tests"
    cases.write_text("# note\n" + cases.read_text(encoding="utf-8"), encoding="utf-8")

    assert window.tree.load()

    assert panel.table.currentRow() == 1 and panel.rows[1].line == before + 1
    assert panel.source.textCursor().blockNumber() == before


def test_shift_after_a_reload_keeps_the_restored_rows(app: QApplication, tmp_path: Path) -> None:
    """verifies: TOOL-UIX-210"""
    from PySide6.QtTest import QTest

    from tests.rep.test_tree import _case, _project

    _project(tmp_path, [_case(f"c.{n}", "add") for n in range(1, 7)])
    window = MainWindow()
    panel = window.tree
    assert window.project.open_project(str(tmp_path)) and panel.load()
    window.resize(900, 600)
    window.tabs.setCurrentWidget(panel)
    window.show()

    def click(name: str, modifier: Qt.KeyboardModifier) -> None:
        panel.view.expandAll()
        app.processEvents()
        (item,) = panel.model.findItems(name, Qt.MatchFlag.MatchRecursive)
        QTest.mouseClick(
            panel.view.viewport(), Qt.MouseButton.LeftButton, modifier, panel.view.visualRect(item.index()).center()
        )

    for keep in ("c.1", "c.3", "c.4", "c.5"):  # several, so that the order they are restored in matters
        click(keep, Qt.KeyboardModifier.ControlModifier)
    click("c.6", Qt.KeyboardModifier.ControlModifier)
    panel.show_tree()
    click("c.6", Qt.KeyboardModifier.ShiftModifier)
    assert sorted(i.rsplit(":", 1)[1] for i in panel.selected_ids()) == ["c.1", "c.3", "c.4", "c.5", "c.6"]
    window.close()

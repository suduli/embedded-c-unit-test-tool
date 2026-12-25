# implements: TOOL-UIX-370
"""Loading the tree and running a command leave the window working, and Cancel leaves no process behind."""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path

import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from ectt.gui import enginerun
from ectt.gui import window as window_module
from ectt.gui.window import MainWindow

# A command that starts a process of its own, as analysis starts the compiler, and waits for it.
_CHILD = (
    "import subprocess, sys, pathlib\n"
    "child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(120)'])\n"
    "pathlib.Path(sys.argv[1]).write_text(f'{child.pid}\\n')\n"
    "child.wait()\n"
)


def _alive(pid: int) -> bool:
    if sys.platform == "win32":
        listed = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True, check=False)
        return str(pid) in listed.stdout
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


def _until(app: QApplication, done: Callable[[], object], seconds: float = 30) -> None:
    deadline = time.monotonic() + seconds
    while not done():
        assert time.monotonic() < deadline, "timed out"
        app.processEvents()
        time.sleep(0.02)


def _hang(monkeypatch: pytest.MonkeyPatch, module: object, pid_file: Path) -> None:
    monkeypatch.setattr(module, "process_command", lambda _argv: (sys.executable, ["-c", _CHILD, str(pid_file)]))


def _grandchild(app: QApplication, pid_file: Path) -> int:
    _until(app, lambda: pid_file.exists() and pid_file.read_text().endswith("\n"))
    pid = int(pid_file.read_text())
    assert _alive(pid)
    return pid


@pytest.mark.parametrize("how", ["cancel", "close", "replaced"])
def test_a_tree_load_keeps_the_window_working_and_cancel_kills_its_processes(
    app_instance: QApplication, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, how: str
) -> None:
    window = MainWindow()
    panel = window.tree
    window.project.session.root = str(tmp_path)
    pid_file = tmp_path / "pid"
    _hang(monkeypatch, enginerun, pid_file)
    ticks, ended = [], []
    timer = QTimer()
    timer.timeout.connect(lambda: ticks.append(1))
    timer.start(10)
    panel.load_async(lambda: ended.append(1))
    pid = _grandchild(app_instance, pid_file)
    try:
        _until(app_instance, lambda: len(ticks) > 3)
        assert panel.loading and panel.cancel_button.isEnabled() and not panel.run_button.isEnabled()
        assert window.actions_by_name["cancel"].isEnabled() and not ended
        if how == "cancel":
            window.cancel()
            assert ended == [1] and not panel.loading and "cancelled" in panel.message.text()
        elif how == "close":
            window.close()
            assert not panel.loading and not ended
        else:
            pid_file.unlink()
            panel.load_async()
            second = _grandchild(app_instance, pid_file)
            panel.cancel()
            _until(app_instance, lambda: not _alive(second))
            assert ended == [1]
        _until(app_instance, lambda: not _alive(pid))
    finally:
        if _alive(pid):
            os.kill(pid, signal.SIGTERM)


def test_an_operation_such_as_analyze_can_be_cancelled(
    app_instance: QApplication, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    window = MainWindow()
    pid_file = tmp_path / "pid"
    _hang(monkeypatch, window_module, pid_file)
    names = [window.operations.item(i).text() for i in range(window.operations.count())]
    window.operations.setCurrentRow(names.index("version"))
    window.run_button.click()
    pid = _grandchild(app_instance, pid_file)
    try:
        assert not window.run_bar.isHidden() and window.actions_by_name["cancel"].isEnabled()
        window.cancel()
        _until(app_instance, lambda: window._process is None and not _alive(pid))
        assert window.run_bar.isHidden() and not window.actions_by_name["cancel"].isEnabled()
    finally:
        if _alive(pid):
            os.kill(pid, signal.SIGTERM)


def test_a_loaded_tree_comes_from_the_commands(app_instance: QApplication, tmp_path: Path) -> None:
    from tests.rep.test_tree import _case
    from tests.rep.test_tree import _project as tree_project

    tree_project(tmp_path, [_case("c.1", "add")])
    window = MainWindow()
    assert window.project.open_project(str(tmp_path))
    assert window.tree.loading and window.tree.wait_loaded()
    assert window.actions_by_name["run"].isEnabled() and window.tree.bar.isHidden()


def test_a_path_that_is_not_ascii_loads_the_same_through_a_process(
    app_instance: QApplication, tmp_path: Path
) -> None:
    from tests.rep.test_tree import _case
    from tests.rep.test_tree import _project as tree_project

    root = tmp_path / "prüf 測"
    root.mkdir()
    tree_project(root, [_case("c.1", "add")])
    window = MainWindow()
    assert window.project.open_project(str(root)) and window.tree.wait_loaded()
    through_processes = window.tree.tree
    assert window.tree.load() and window.tree.tree == through_processes
    window.project.session.root = str(root / "nö")
    window.tree.load_async()
    window.tree.wait_loaded()
    assert "prüf 測" in window.tree.message.text() and "nö" in window.tree.message.text()


def test_saving_a_case_during_a_run_leaves_the_run_bar_alone(
    app_instance: QApplication, monkeypatch: pytest.MonkeyPatch
) -> None:
    window = MainWindow()
    loads: list[int] = []
    monkeypatch.setattr(window.tree, "load_async", lambda *_: loads.append(1))
    monkeypatch.setattr(type(window.tree), "running", property(lambda _self: True))
    window._cases_saved()
    assert not loads

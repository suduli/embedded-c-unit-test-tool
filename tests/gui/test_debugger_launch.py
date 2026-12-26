# verifies: TOOL-UIX-230, TOOL-EXE-070, TOOL-UIX-010
"""Launching a test case under a debugger, from the command line and from the tree. Real libclang, gcc and gdb.

No test opens a console: the window's opener is replaced, and gdb is run with ``--batch``.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any

import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import QModelIndex
from PySide6.QtWidgets import QApplication

from ectt.gui import commandline, debuglaunch
from ectt.gui.commandlog import LOG, console_lines
from ectt.gui.window import MainWindow
from ectt.prj.environments import (
    ENVIRONMENT_FRAMEWORKS,
    Environment,
    create_environment,
)
from ectt.prj.project import Project
from ectt.tcm.datacases import (
    DataDrivenTestCase,
    TestCaseExpected,
    TestCaseInputs,
    TestCasesFile,
    refresh_digest,
    save_test_cases_file,
)
from tests.cli.stub_project import UNIT, analyzed, cli

pytestmark = pytest.mark.skipif(shutil.which("gcc") is None, reason="needs gcc on PATH")
needs_gdb = pytest.mark.skipif(shutil.which("gdb") is None, reason="needs gdb on PATH")

CODE = "int add(int a, int b) { return a + b; }\n"
HEADER = "#define UNUSED 0\n"


def _project(tmp_path: Path, coverage: str = "none") -> Path:
    tmp_path.mkdir(exist_ok=True)
    root = analyzed(tmp_path, CODE, HEADER)
    project = Project.create(root, name="Demo")
    create_environment(
        project, Environment("host", "gcc", "host", ENVIRONMENT_FRAMEWORKS[0], sources=(UNIT,), coverage=coverage)
    )
    cases = tuple(
        refresh_digest(DataDrivenTestCase(
            case_id=case_id, unit=UNIT, function="add",
            inputs=TestCaseInputs(parameters={"a": a, "b": b}),
            expected=TestCaseExpected(return_value=total),
            stubs=(),
        ))
        for case_id, a, b, total in (("c_one", "1", "2", "3"), ("c_two", "5", "6", "11"))
    )
    (root / "tests").mkdir()
    save_test_cases_file(TestCasesFile("1", cases), root / "tests" / "calc.tests")
    return root


def _generated(tmp_path: Path, root: Path) -> list[str]:
    """``debug-prepare`` arguments for the harness generated from the project's cases."""
    cases = str(root / "tests" / "calc.tests")
    code, _out, err = cli("generate-harness", "--analysis", str(tmp_path / "ana" / "analysis.json"), "--unit", UNIT,
                          "--output", str(tmp_path / "o" / "gen"), "--test-cases", cases)
    assert code == 0, err
    return ["debug-prepare", "--root", str(root), "--unit", UNIT, "--harness", str(tmp_path / "o" / "gen" / "calc"),
            "--output", str(tmp_path / "o" / "debug"), "--test-cases", cases]


def _prepare(argv: list[str], *more: str) -> dict[str, Any]:
    code, out, err = cli(*argv, *more)
    assert code == 0, out + err
    return json.loads(out)


def _batch(argv: list[str], cwd: str) -> str:
    """The launch command itself, made non-interactive: what it shows at the stop, then to the end."""
    command = [argv[0], "-nx", "--batch", *argv[1:-1], "-ex", "bt", "-ex", "continue", argv[-1]]
    done = subprocess.run(command, cwd=cwd, capture_output=True, encoding="utf-8", errors="replace",
                          stdin=subprocess.DEVNULL, timeout=120, check=False)
    return done.stdout + done.stderr


def _hits(shown: str) -> list[tuple[str, str]]:
    return re.findall(r"Breakpoint \d+(?:\.\d+)?, (?:0x[0-9a-f]+ in )?(\w+) \(([^)]*)\)", shown)


@needs_gdb
@pytest.mark.parametrize("folder", ["plain", "a é ü"])
def test_the_command_stops_in_the_function_under_test_for_the_chosen_case_only(tmp_path: Path, folder: str) -> None:
    root = _project(tmp_path / folder)

    view = _prepare(_generated(tmp_path / folder, root), "--test", "c_two")

    assert (view["breakpoint"], view["stops_at"], view["test"]) == ("add", "function", "c_two")
    # No argument with a space: the gdb.exe of some MinGW builds is a wrapper that splits one there.
    assert view["argv"][1:] == ["-quiet", "-x", "ectt_debug.gdb", "ectt_tests.exe"]
    script = (Path(view["cwd"]) / "ectt_debug.gdb").read_text(encoding="mbcs" if os.name == "nt" else "utf-8")
    assert "set args --ectt-select c_two\nbreak add\nrun\n" in script
    shown = _batch(view["argv"], view["cwd"])
    assert _hits(shown) == [("add", "a=5, b=6")], shown  # once, with the values of c_two and not of c_one
    assert "ectt_run_case_c_two" in shown and "exited normally" in shown, shown
    assert "return a + b" in shown, shown  # the source is found, accents in its path or not


@needs_gdb
def test_the_launch_json_breaks_in_the_function_and_never_replaces_an_edited_one(tmp_path: Path) -> None:
    root = _project(tmp_path)
    theirs = root / ".vscode" / "launch.json"
    theirs.parent.mkdir()
    theirs.write_text("mine", encoding="utf-8")
    argv = _generated(tmp_path, root)

    view = _prepare(argv, "--test", "c_one")

    written = Path(view["launch_json"])
    assert written == tmp_path / "o" / "debug" / ".vscode" / "launch.json"
    (config,) = json.loads(written.read_text(encoding="utf-8"))["configurations"]
    assert config["program"] == view["program"] and config["args"] == ["--ectt-select", "c_one"]
    assert config["stopAtEntry"] is False
    # What the VS Code C/C++ extension sends gdb: the setup commands first, then the program.
    replay = [
        *(command["text"] for command in config["setupCommands"]),
        f'-file-exec-and-symbols "{Path(config["program"]).as_posix()}"',
        f'-exec-arguments {" ".join(config["args"])}',
        "-exec-run",
        "-gdb-exit",
    ]
    done = subprocess.run([config["miDebuggerPath"], "-nx", "--interpreter=mi"], input="\n".join(replay) + "\n",
                          cwd=config["cwd"], capture_output=True, text=True, timeout=120, check=False)
    assert 'reason="breakpoint-hit"' in done.stdout and 'func="add"' in done.stdout, done.stdout

    assert _prepare(argv, "--test", "c_two")["launch_json"] == str(written)  # its own file is brought up to date
    written.write_text("edited by hand", encoding="utf-8")
    again = _prepare(argv, "--test", "c_one")
    assert again["launch_json"] == "" and "not replaced" in again["launch_json_kept"]
    assert written.read_text(encoding="utf-8") == "edited by hand"
    assert theirs.read_text(encoding="utf-8") == "mine"


@pytest.mark.parametrize("named", [[], ["--debugger", "no-such-debugger"]])
def test_a_missing_debugger_says_what_to_do(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, named: list[str]) -> None:
    root = _project(tmp_path)
    argv = _generated(tmp_path, root)
    monkeypatch.setenv("PATH", str(tmp_path))

    code, _out, err = cli(*argv, "--test", "c_one", *named)

    assert code != 0 and "--debugger" in err and ("GDB" in err or "no-such-debugger" in err), err
    assert not (tmp_path / "o" / "debug").exists()


def test_lldb_gets_an_argument_list_of_its_own(tmp_path: Path) -> None:
    root = _project(tmp_path)
    fake = tmp_path / ("lldb.exe" if os.name == "nt" else "lldb")
    fake.write_bytes(b"")
    fake.chmod(0o755)

    view = _prepare(_generated(tmp_path, root), "--test", "c_one", "--debugger", str(fake))

    assert view["debugger"] == "lldb"
    assert view["argv"][1:] == ["-o", "breakpoint set --name add", "-o", "run", "--",
                                view["program"], "--ectt-select", "c_one"]


@needs_gdb
def test_a_hand_written_test_stops_at_its_start_unless_the_function_is_named(tmp_path: Path) -> None:
    root = _project(tmp_path)
    argv = _generated(tmp_path, root)
    harness = tmp_path / "o" / "gen" / "calc" / "harness.c"
    cases = "/* ectt:generated-cases begin */"  # what follows it is generated; a test written by hand goes before
    written = 'void ectt_test_by_hand(void) { if (add(7, 8) != 15) { ectt_fail("a", "15", "x", "h.c", 1u); } }\n'
    harness.write_text(harness.read_text(encoding="utf-8").replace(cases, written + cases), encoding="utf-8")

    plain = _prepare(argv, "--test", "by_hand")
    assert (plain["breakpoint"], plain["stops_at"]) == ("ectt_test_by_hand", "test")

    named = _prepare(argv, "--test", "by_hand", "--function", "add")
    assert (named["breakpoint"], named["stops_at"]) == ("add", "function")
    assert _hits(_batch(named["argv"], named["cwd"])) == [("add", "a=7, b=8")]


def test_what_cannot_be_debugged_is_refused(tmp_path: Path) -> None:
    root = _project(tmp_path)
    argv = _generated(tmp_path, root)

    for more, wanted in (
        (["--test", "nope"], "nope"),
        (["--test", "c_one", "--function", "add\nshell echo"], "C function name"),
    ):
        code, _out, err = cli(*argv, "--debugger", shutil.which("gcc") or "", *more)
        assert code != 0 and wanted in err, err

    cases = root / "tests" / "calc.tests"
    cases.write_text(cases.read_text(encoding="utf-8").replace("'11'", "'12'").replace('"11"', '"12"'), encoding="utf-8")
    code, _out, err = cli(*argv, "--debugger", shutil.which("gcc") or "", "--test", "c_two")
    assert code != 0 and "c_two" in err, err  # the harness is older than the case


def _select(window: MainWindow, name: str) -> None:
    model = window.tree.model

    def find(index: QModelIndex) -> QModelIndex | None:
        for row in range(model.rowCount(index)):
            child = model.index(row, 0, index)
            if str(child.data()).startswith(name):
                return child
            found = find(child)
            if found is not None:
                return found
        return None

    index = find(QModelIndex())
    assert index is not None, name
    window.tree.view.selectionModel().clearSelection()  # a modifier another test left pressed would add to it
    window.tree.view.setCurrentIndex(index)


def _finish_debug(app: QApplication, panel: Any) -> None:
    deadline = time.monotonic() + 120
    while time.monotonic() < deadline and panel.debugging:
        app.processEvents()
        time.sleep(0.02)
    assert not panel.debugging


def _run_all(app: QApplication, window: MainWindow) -> None:
    panel = window.tree
    panel.view.selectionModel().clearSelection()
    panel.view.setCurrentIndex(panel.model.index(0, 0))
    panel.run_all()
    deadline = time.monotonic() + 180
    while time.monotonic() < deadline and (panel.running or panel.loading):
        app.processEvents()
        time.sleep(0.02)
    assert not panel.running and panel.wait_loaded()


@needs_gdb
def test_the_tree_opens_the_debugger_on_the_chosen_case(
    app_instance: QApplication, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _project(tmp_path, coverage="line")  # a coverage run keeps no executable; debugging builds its own
    opened: list[tuple[list[str], str]] = []
    monkeypatch.setattr(debuglaunch, "open_console", lambda argv, cwd: opened.append((argv, cwd)) or "")
    window = MainWindow()
    panel = window.tree
    panel.analysis.setText(str(tmp_path / "ana" / "analysis.json"))
    assert window.project.open_project(str(root)) and panel.load()
    _select(window, "add")
    assert not panel.debug_button.isEnabled()  # a function, not one test
    _select(window, "c_two")
    assert panel.debug_button.isEnabled()

    panel.debug_button.click()
    assert not panel.run_button.isEnabled() and panel.cancel_button.isEnabled()
    _finish_debug(app_instance, panel)

    ((argv, cwd),) = opened
    assert argv[1:] == ["-quiet", "-x", "ectt_debug.gdb", "ectt_tests.exe"]
    assert "set args --ectt-select c_two\n" in (Path(cwd) / "ectt_debug.gdb").read_text(encoding="utf-8")
    assert _hits(_batch(argv, cwd)) == [("add", "a=5, b=6")]
    assert "add" in panel.message.text() and panel.run_button.isEnabled()
    assert panel.load() and not panel.tree.problems  # the debug folder is not read as a run
    _run_all(app_instance, window)  # debugged before its first run: the debug folder must not be in the way
    assert panel.tree is not None and panel.tree.node.counts["pass"] == 2, panel.console.toPlainText()
    window.close()


@needs_gdb
def test_the_tree_debugs_a_harness_that_is_not_generated_again(
    app_instance: QApplication, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Run builds such a harness as it is (``generate-harness`` refuses to rewrite it); Debug test must too."""
    root = _project(tmp_path)
    opened: list[tuple[list[str], str]] = []
    monkeypatch.setattr(debuglaunch, "open_console", lambda argv, cwd: opened.append((argv, cwd)) or "")
    window = MainWindow()
    panel = window.tree
    panel.analysis.setText(str(tmp_path / "ana" / "analysis.json"))
    assert window.project.open_project(str(root)) and panel.load()
    _run_all(app_instance, window)
    harness = next((root / "build").rglob("harness.c"))
    marker = "/* ectt:generated-cases begin */"
    written = 'void ectt_test_by_hand(void) { if (add(7, 8) != 15) { ectt_fail("a", "15", "x", "h.c", 1u); } }\n'
    harness.write_text(harness.read_text(encoding="utf-8").replace(marker, written + marker), encoding="utf-8")
    assert panel.load()

    _select(window, "c_two")
    panel.debug_button.click()
    _finish_debug(app_instance, panel)

    assert opened, panel.console.toPlainText()
    ((argv, cwd),) = opened
    assert _hits(_batch(argv, cwd)) == [("add", "a=5, b=6")]
    assert "not generated again" in panel.console.toPlainText()
    window.close()


@pytest.mark.parametrize("system", ["nt", "posix"])
def test_the_console_is_opened_with_an_argument_list(monkeypatch: pytest.MonkeyPatch, system: str) -> None:
    started: list[tuple[object, dict[str, Any]]] = []
    monkeypatch.setattr(commandline.subprocess, "Popen", lambda argv, **kw: started.append((argv, kw)))
    monkeypatch.setattr(commandline.subprocess, "CREATE_NEW_CONSOLE", 16, raising=False)
    monkeypatch.setattr(debuglaunch.sys, "platform", "win32" if system == "nt" else "linux")
    monkeypatch.setattr(debuglaunch.shutil, "which", lambda name: f"/usr/bin/{name}")
    command = ["gdb", "--args", "a b/é.exe"]

    assert debuglaunch.open_console(command, "a b") == ""

    ((argv, options),) = started
    assert argv[-len(command):] == command and "shell" not in options and options["cwd"] == "a b"
    line = console_lines(LOG.entries()[-1], finished=False, last_dir="a b")[0]
    assert line.startswith("gdb ") and "ectt.cli" not in line  # the Console tab shows the debugger, to be run again


def test_without_a_terminal_the_command_is_shown_to_copy(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(debuglaunch.sys, "platform", "linux")
    monkeypatch.setattr(debuglaunch.shutil, "which", lambda name: None)

    assert "'a b'" in debuglaunch.open_console(["gdb", "a b"], ".")

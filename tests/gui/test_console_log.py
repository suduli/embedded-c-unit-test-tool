# implements: TOOL-UIX-240
"""The command log behind the Console tab: what is recorded, how it reads back, and that nothing bypasses it."""

from __future__ import annotations

import ast
import shlex
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest

from ectt.gui.commandlog import (
    LOG,
    CommandLog,
    LogEntry,
    cancelled_outcome,
    change_directory_line,
    console_lines,
    exit_outcome,
    raised_outcome,
    runnable_line,
)
from ectt.gui.engine import call

GUI = Path(__file__).resolve().parents[2] / "src" / "ectt" / "gui"

# Arguments that a shell (or the Windows C runtime) easily splits or mangles.
TRICKY = [
    "build-run", "--root", "C:/my project", "--cflags", "-DNAME='x' \"y\"", "--path", "a\\b", "--empty", "",
    "$HOME", "a&b|c<d>e^f", "trailing\\",
]


@pytest.fixture(autouse=True)
def fresh_log() -> Iterator[None]:
    LOG.clear()
    yield
    LOG.clear()


def _split_line(line: str) -> list[str]:
    """The words a shell (POSIX) or CommandLineToArgvW (Windows) makes of ``line``."""
    if sys.platform != "win32":
        return shlex.split(line)
    import ctypes
    from ctypes import wintypes

    shell32 = ctypes.windll.shell32  # type: ignore[attr-defined]
    shell32.CommandLineToArgvW.restype = ctypes.POINTER(wintypes.LPWSTR)
    count = ctypes.c_int()
    words = shell32.CommandLineToArgvW(line, ctypes.byref(count))
    try:
        return [words[index] for index in range(count.value)]
    finally:
        ctypes.windll.kernel32.LocalFree(words)  # type: ignore[attr-defined]


def test_an_engine_call_is_recorded_with_its_argv_and_its_exit(tmp_path: Path) -> None:
    """verifies: TOOL-UIX-240 - in-process ok and refused."""
    ok = call(["version"])
    refused = call(["project-show", "--root", str(tmp_path / "not-a-project")])
    first, second = LOG.entries()
    assert first.argv == ("version",) and first.outcome == exit_outcome(0) and ok.ok
    assert second.argv == ("project-show", "--root", str(tmp_path / "not-a-project"))
    assert second.outcome == exit_outcome(refused.code) and not refused.ok


def test_a_call_the_parser_rejects_is_recorded_as_raised_and_still_raises() -> None:
    """verifies: TOOL-UIX-240 - the parser exits instead of returning; the log must not leave it running."""
    with pytest.raises(SystemExit):
        call(["no-such-operation"])
    assert LOG.entries()[0].outcome == raised_outcome()


def test_the_first_outcome_stands_so_a_cancel_is_not_replaced_by_the_exit_after_it() -> None:
    """verifies: TOOL-UIX-240 - a cancelled run reads cancelled, not the code the kill produced."""
    log = CommandLog()
    entry = log.begin(["build-run"], "/work")
    log.finish(entry, cancelled_outcome())
    log.finish(entry, exit_outcome(-9))
    assert entry.outcome == cancelled_outcome()


def test_each_command_gets_its_own_number_for_its_outcome_to_refer_to() -> None:
    """verifies: TOOL-UIX-240 - with two runs in flight, each exit is attributed to its own command."""
    log = CommandLog()
    first = log.begin(["build-run"], "/work")
    second = log.begin(["version"], "/work")
    log.finish(second, exit_outcome(0))
    log.finish(first, exit_outcome(1))
    assert (first.number, second.number) == (1, 2)
    assert console_lines(second, finished=True, last_dir=None) == ["# [2] exit code 0"]
    assert console_lines(first, finished=True, last_dir=None) == ["# [1] exit code 1"]


def test_a_crash_is_recorded_as_a_crash_not_as_an_exit_code() -> None:
    """verifies: TOOL-UIX-240"""
    log = CommandLog()
    entry = log.begin(["build-run"], "/work")
    log.finish(entry, exit_outcome(-11, crashed=True))
    assert entry.outcome == "crashed"


def test_listeners_hear_each_begin_and_finish_until_they_unsubscribe() -> None:
    """verifies: TOOL-UIX-240"""
    log = CommandLog()
    heard: list[tuple[str, bool]] = []

    def listener(entry: LogEntry, finished: bool) -> None:
        heard.append((entry.argv[0], finished))

    log.subscribe(listener)
    entry = log.begin(["version"], "/work")
    log.finish(entry, exit_outcome(0))
    log.unsubscribe(listener)
    log.begin(["version"], "/work")
    assert heard == [("version", False), ("version", True)]


def test_the_history_is_bounded_and_the_oldest_commands_drop_out_first() -> None:
    """verifies: TOOL-UIX-240"""
    log = CommandLog(limit=2)
    for name in ("analyze", "build-run", "version"):
        log.begin([name], "/work")
    assert [entry.argv for entry in log.entries()] == [("build-run",), ("version",)]


def test_a_posix_line_splits_back_into_the_same_arguments() -> None:
    """verifies: TOOL-UIX-240 - arguments with spaces, quotes, backslashes and shell metacharacters."""
    if sys.platform == "win32":
        pytest.skip("POSIX quoting")
    assert shlex.split(runnable_line(TRICKY, windows=False))[3:] == TRICKY


def test_a_windows_line_splits_back_into_the_same_arguments() -> None:
    """verifies: TOOL-UIX-240 - the Microsoft C runtime reads the Windows line back as the same arguments."""
    if sys.platform != "win32":
        pytest.skip("Windows quoting")
    assert _split_line(runnable_line(TRICKY, windows=True))[3:] == TRICKY


def test_the_line_run_from_another_directory_gives_the_same_answer(tmp_path: Path) -> None:
    """verifies: TOOL-UIX-240 - paste the line in a different directory and get the same result."""
    direct = subprocess.run(
        [sys.executable, "-m", "ectt.cli", "version"], cwd=tmp_path, capture_output=True, text=True, check=False
    )
    pasted = subprocess.run(_split_line(runnable_line(["version"])), cwd=tmp_path, capture_output=True, text=True, check=False)
    assert direct.returncode == pasted.returncode == 0
    assert pasted.stdout == direct.stdout


def test_the_directory_is_changed_to_once_per_change_of_directory() -> None:
    """verifies: TOOL-UIX-240 - a relative path in a command resolves against the directory it ran in."""
    entry = LogEntry(1, ("version",), "/work")
    assert console_lines(entry, finished=False, last_dir=None) == [change_directory_line("/work"), runnable_line(["version"])]
    assert console_lines(entry, finished=False, last_dir="/work") == [runnable_line(["version"])]


def test_a_windows_directory_with_shell_metacharacters_is_quoted_so_it_cannot_run_anything() -> None:
    """verifies: TOOL-UIX-240 - a directory named with & must not split the line in cmd.exe."""
    assert change_directory_line(r"C:\proj & calc", windows=True) == 'pushd "C:\\proj & calc"'


def test_the_status_lines_are_comments_so_a_pasted_tab_runs_only_commands() -> None:
    """verifies: TOOL-UIX-240 - the outcome carries no user text, so no status line can run anything."""
    entry = LogEntry(3, ("version",), "/work", outcome=exit_outcome(0))
    assert console_lines(entry, finished=True, last_dir="/work") == ["# [3] exit code 0"]


def test_a_windows_value_with_shell_metacharacters_is_quoted_in_the_line() -> None:
    """verifies: TOOL-UIX-240 - CommandLineToArgvW does not see cmd.exe syntax, so check the text itself."""
    assert '"a&b|c<d>e^f"' in runnable_line(["x", "a&b|c<d>e^f"], windows=True)


def test_a_windows_interpreter_path_stays_bare_so_PowerShell_reads_it_as_a_command() -> None:
    """verifies: TOOL-UIX-240 - a quoted first word is a string in PowerShell, not a command."""
    assert runnable_line(["version"], windows=True).startswith(sys.executable + " -m ectt.cli ")


def test_nothing_in_the_window_starts_a_command_outside_the_log() -> None:
    """verifies: TOOL-UIX-240 - a new process starter or engine path that skips the log fails here."""
    for path in sorted(GUI.glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        calls = [node for node in ast.walk(tree) if isinstance(node, ast.Call)]
        recorded = sum(
            1 for call_node in calls
            if isinstance(call_node.func, ast.Attribute) and call_node.func.attr == "begin"
            and isinstance(call_node.func.value, ast.Name) and call_node.func.value.id == "LOG"
        )
        # Any start of a process, whatever its overload: QProcess.start(program, args), start(command_line),
        # startDetached, execute, and keyword forms. A panel's own ``self.start(plan, planned)`` is not one, and
        # a zero-argument start (a timer or a clock) is not one either.
        starts = sum(
            1 for call_node in calls
            if isinstance(call_node.func, ast.Attribute) and call_node.func.attr in {"start", "startDetached", "execute"}
            and (call_node.args or call_node.keywords)
            and not (isinstance(call_node.func.value, ast.Name) and call_node.func.value.id == "self")
        )
        assert starts <= recorded, f"{path.name}: {starts} process start(s) but {recorded} recorded"
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module in {"ectt.cli", "ectt.cli.dispatch"}:
                names = {alias.name for alias in node.names}
                assert path.name == "engine.py" or not names & {"dispatch", "run"}, f"{path.name} imports the engine entry point"
            if isinstance(node, ast.Import):
                assert path.name == "engine.py" or not any(alias.name.startswith("ectt.cli.dispatch") for alias in node.names)
            if path.name != "commandline.py":
                # Any route to subprocess (an alias, a from-import, a bare name) is a process the log does not see.
                if isinstance(node, ast.Import):
                    assert not any(alias.name == "subprocess" for alias in node.names), f"{path.name} imports subprocess"
                if isinstance(node, ast.ImportFrom):
                    assert node.module != "subprocess", f"{path.name} imports from subprocess"

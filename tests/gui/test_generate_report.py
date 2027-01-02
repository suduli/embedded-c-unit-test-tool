# verifies: TOOL-UIX-280
"""Generate report: the last run's published coverage becomes an HTML report, or the window says why not."""

from __future__ import annotations

import hashlib
import io
import json
import os
import shutil
import time
from pathlib import Path

import pytest

pytest.importorskip("PySide6")

from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QApplication

from ectt.cli.dispatch import run
from ectt.gui import theme
from ectt.gui.environments import EnvironmentForm
from ectt.gui.window import MainWindow
from ectt.rep.tree import unit_key
from ectt.tcm.datacases import (
    DataDrivenTestCase,
    TestCaseExpected,
    TestCaseInputs,
    TestCasesFile,
    refresh_digest,
    save_test_cases_file,
)

UNIT = "src/calc.c"
SOURCE = "int add(int a, int b)\n{\n    if (a > 0 && b > 0) {\n        return a + b;\n    }\n    return 0;\n}\n"

needs_gcc = pytest.mark.skipif(shutil.which("gcc") is None or shutil.which("gcov") is None, reason="needs gcc and gcov")


def _wait(done, seconds: float = 120) -> None:  # type: ignore[no-untyped-def]
    deadline = time.monotonic() + seconds
    while not done():
        assert time.monotonic() < deadline
        QApplication.processEvents()
        time.sleep(0.02)


@pytest.fixture
def opened(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    urls: list[str] = []
    monkeypatch.setattr(QDesktopServices, "openUrl", lambda url: urls.append(url.toLocalFile()) or True)
    return urls


@pytest.fixture
def made(tmp_path: Path):  # type: ignore[no-untyped-def]
    """A window on an analysed project whose path has a space and a non-ASCII letter, and the analysis path."""
    root = tmp_path / "my projekt é"
    (root / "src").mkdir(parents=True)
    (root / UNIT).write_text(SOURCE, encoding="utf-8")
    compdb = [{"directory": str(root), "file": UNIT, "arguments": ["gcc", "-c", UNIT]}]
    (tmp_path / "compile_commands.json").write_text(json.dumps(compdb), encoding="utf-8")
    err = io.StringIO()
    code = run(["analyze", "--compdb", str(tmp_path / "compile_commands.json"), "--root", str(root),
                "--output", str(tmp_path / "ana"), "--system-headers-from", "gcc"], stdout=io.StringIO(), stderr=err)
    assert code == 0, err.getvalue()
    window = MainWindow()
    assert window.project.create_project(str(root))
    assert window.project.save_environment(
        EnvironmentForm(name="host", sources_text=UNIT, coverage="line"), existing=False
    ), window.project.status.text()
    yield window, root, str(tmp_path / "ana" / "analysis.json")
    window.close()


def _action(window: MainWindow):  # type: ignore[no-untyped-def]
    return window.actions_by_name["generate_report"]


def _publish(window: MainWindow, root: Path, text: str = "{}") -> Path:
    """A published document put where a run leaves it."""
    assert window.tree.tree is not None
    path = window.tree.tree.output / "host" / "results" / unit_key(UNIT) / "ectt-coverage.gcov.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    later = (root / UNIT).stat().st_mtime + 10
    os.utime(path, (later, later))
    return path


@needs_gcc
def test_a_pasted_analysis_path_is_run_and_its_coverage_becomes_a_report(made, opened) -> None:  # type: ignore[no-untyped-def]
    window, _root, analysis = made
    assert window.tree.wait_loaded() and not _action(window).isEnabled()

    case = refresh_digest(DataDrivenTestCase(
        case_id="c.1", unit=UNIT, function="add", inputs=TestCaseInputs(parameters={"a": "1", "b": "2"}),
        expected=TestCaseExpected(return_value="3"), stubs=(), content_digest="",
    ))
    (_root / "tests").mkdir(exist_ok=True)
    save_test_cases_file(TestCasesFile("1", (case,)), _root / "tests" / "calc.tests")
    assert window.tree.load()
    window.tree.analysis.setText(analysis)  # pasted: Load tree is not pressed
    window.tree.run_all()
    _wait(lambda: not window.tree.running and not window.tree.loading)

    assert window.tree.tree.analysis == analysis
    assert _action(window).isEnabled(), window.coverage.why.text() + window.tree.console.toPlainText()
    assert window.coverage.generate.isEnabled()
    _action(window).trigger()
    assert window.actions_by_name["cancel"].isEnabled() and not _action(window).isEnabled()
    _wait(lambda: window._process is None)

    assert len(opened) == 1, window.console.toPlainText()
    html = Path(opened[0]).read_text(encoding="utf-8")
    assert UNIT in html and str(_root).replace("\\", "/") not in html
    assert "mcdc_version_unknown" not in window.console.toPlainText()


def test_without_published_coverage_the_action_is_off_and_says_why(made) -> None:  # type: ignore[no-untyped-def]
    window, root, _analysis = made
    assert window.tree.load()
    assert not _action(window).isEnabled() and not window.coverage.generate.isEnabled()
    assert "no coverage" in window.coverage.why.text().lower()
    assert window.coverage.why.text() in _action(window).toolTip()

    document = _publish(window, root)
    window.tree.load()
    assert _action(window).isEnabled() and window.coverage.why.text() == ""

    os.utime(document, (0, 0))  # measured before the source changed
    window.generate_report()
    assert window._process is None and "changed" in window.coverage.why.text()

    later_run = document.with_name("inputs.json")
    _publish(window, root)
    later_run.write_text("{}", encoding="utf-8")
    os.utime(later_run, (document.stat().st_mtime + 10,) * 2)
    window.generate_report()
    assert window._process is None and "last run" in window.coverage.why.text()


@pytest.mark.parametrize("how", ["cancel", "failure"])
def test_a_report_that_is_cancelled_or_refused_opens_nothing(made, opened, how: str) -> None:  # type: ignore[no-untyped-def]
    window, root, _analysis = made
    assert window.tree.load()
    _publish(window, root, "not a gcov document")
    window.tree.load()
    window.generate_report()
    assert window._process is not None
    if how == "cancel":
        window.cancel()
    _wait(lambda: window._process is None)
    assert opened == [] and not list(window.tree.tree.output.rglob("*.html"))


def test_every_toolbar_action_is_in_sight_at_the_smallest_size(made) -> None:  # type: ignore[no-untyped-def]
    app = QApplication.instance()
    before = app.font(), app.palette(), app.styleSheet()
    theme.install(app)  # before the window, as the application does: the widths are those of its own font
    try:
        window = MainWindow()
        assert window.project.open_project(str(made[1]))
        window.resize(1024, 640)
        window.show()
        QApplication.processEvents()
        buttons = [window.toolbar.widgetForAction(a) for a in window.toolbar.actions() if a.text()]
        assert [b.text() for b in buttons if not b.isVisible()] == []
    finally:
        app.setFont(before[0])
        app.setPalette(before[1])
        app.setStyleSheet(before[2])


def test_a_report_is_refused_when_a_header_of_the_run_changed(made) -> None:  # type: ignore[no-untyped-def]
    window, root, _analysis = made
    header = root / "src" / "limit.h"
    header.write_text("#define LIMIT 1\n", encoding="utf-8")
    assert window.tree.load()
    document = _publish(window, root)
    sources = {"src/limit.h": hashlib.sha256(header.read_bytes()).hexdigest()}
    (document.parent / "inputs.json").write_text(json.dumps({"sources": sources}), encoding="utf-8")
    os.utime(document.parent / "inputs.json", (document.stat().st_mtime - 1,) * 2)
    window.tree.load()
    assert _action(window).isEnabled(), window.coverage.why.text()

    header.write_text("#define LIMIT 2\n", encoding="utf-8")
    window.generate_report()

    assert window._process is None and "changed" in window.coverage.why.text()

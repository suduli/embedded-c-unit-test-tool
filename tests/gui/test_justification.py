# verifies: TOOL-UIX-290
"""Recording a coverage-by-analysis justification from the window, over a real build and run."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QDialogButtonBox

from ectt.cov.justification_store import STORE, load_justifications
from ectt.gui.commandlog import LOG
from ectt.gui.justification import JustifyDialog
from ectt.prj.project import Project
from ectt.tcm.datacases import (
    DataDrivenTestCase,
    TestCaseExpected,
    TestCaseInputs,
    TestCasesFile,
    refresh_digest,
    save_test_cases_file,
)
from tests.gui.test_generate_report import (  # noqa: F401 - ``made`` is a fixture
    UNIT,
    _wait,
    made,
    needs_gcc,
)

UNCOVERED = 6  # ``return 0;`` of the fixture's source, which its one case never reaches


def _gcc_14() -> bool:
    if shutil.which("gcc") is None:
        return False
    version = subprocess.run(["gcc", "-dumpversion"], capture_output=True, text=True, check=False).stdout
    return int(version.split(".")[0] or 0) >= 14


def _run(window: Any, root: Path, analysis: str) -> None:
    case = refresh_digest(DataDrivenTestCase(
        case_id="c.1", unit=UNIT, function="add", inputs=TestCaseInputs(parameters={"a": "1", "b": "2"}),
        expected=TestCaseExpected(return_value="3"), stubs=(), content_digest="",
    ))
    (root / "tests").mkdir(exist_ok=True)
    save_test_cases_file(TestCasesFile("1", (case,)), root / "tests" / "calc.tests")
    panel = window.tree
    panel.analysis.setText(analysis)
    assert panel.load()
    panel.run_all()
    _wait(lambda: not panel.running)
    assert panel.wait_loaded()
    window.coverage.choose("host", UNIT)


def _row(panel: Any, line: int) -> int:
    return next(r for r in range(panel.table.rowCount()) if panel.table.item(r, 0).text() == str(line))


def _fill(
    dialog: JustifyDialog, author: str = "A. Reviewer", rationale: str = "-not reachable\n\nin this build #142"
) -> None:
    dialog.author.setText(author)
    dialog.rationale.setPlainText(rationale)


def _ok(dialog: JustifyDialog) -> Any:
    return dialog.buttons.button(QDialogButtonBox.StandardButton.Ok)


@needs_gcc
def test_an_uncovered_line_is_justified_from_the_coverage_tab_through_the_command(made) -> None:  # type: ignore[no-untyped-def]  # noqa: F811
    window, root, analysis = made
    _run(window, root, analysis)
    panel = window.coverage
    before = panel.summary.text()
    panel.table.selectRow(_row(panel, 3))  # a line that ran
    assert not panel.justify.isEnabled()

    panel.table.selectRow(_row(panel, UNCOVERED))
    assert panel.justify.isEnabled()
    panel.justify.click()
    dialog = panel.justify_dialog
    assert f"{UNIT}, line {UNCOVERED}" in dialog.what.text()
    assert not _ok(dialog).isEnabled()
    dialog.author.setText("A. Reviewer")
    assert not _ok(dialog).isEnabled()  # no rationale yet
    _fill(dialog)
    dialog.date.setText("yesterday")
    _ok(dialog).click()
    assert dialog.isVisible() and "date" in dialog.message.text()  # the engine's refusal, nothing lost
    assert not (root / STORE).exists()

    dialog.date.setText("2026-12-25")
    LOG.clear()
    _ok(dialog).click()

    assert panel.justify_dialog is None
    (record,) = load_justifications(Project.open(root))
    assert (record.start_line, record.author, record.rationale) == (
        UNCOVERED, "A. Reviewer", "-not reachable in this build #142"
    )
    (logged,) = [entry for entry in LOG.entries() if entry.argv[0] == "justification-add"][-1:]
    assert not any("\n" in word for word in logged.argv)  # one line to paste
    assert panel.table.item(_row(panel, UNCOVERED), 2).text() == "justified"
    assert panel.summary.text() == f"{before} 1 justified: not counted as covered."
    panel.table.selectRow(_row(panel, UNCOVERED))
    assert not panel.justify.isEnabled()

    (root / UNIT).write_text((root / UNIT).read_text(encoding="utf-8") + "/* changed */\n", encoding="utf-8")
    _run(window, root, analysis)
    assert panel.table.item(_row(panel, UNCOVERED), 2).text() == "uncovered"
    assert "1 justification(s) no longer apply" in panel.summary.text()


@needs_gcc
@pytest.mark.skipif(not _gcc_14(), reason="needs GCC 14 (-fcondition-coverage)")
def test_a_condition_is_justified_from_the_condition_detail(made) -> None:  # type: ignore[no-untyped-def]  # noqa: F811
    window, root, analysis = made
    _run(window, root, analysis)
    window.coverage.conditions.click()
    detail = window.coverage.detail
    _wait(lambda: not detail.busy)
    decision = detail.tree.topLevelItem(0)
    assert not detail.justify.isEnabled()  # a decision is not a condition
    detail.tree.setCurrentItem(decision.child(1))
    assert detail.justify.isEnabled()

    detail.justify.click()
    dialog = detail.justify_dialog
    assert "b > 0" in dialog.what.text()
    _fill(dialog)
    _ok(dialog).click()
    _wait(lambda: not detail.busy)

    (record,) = load_justifications(Project.open(root))
    assert (record.condition, record.expression, record.function) == (1, "a > 0 && b > 0", "add")
    decision = detail.tree.topLevelItem(0)
    assert [decision.child(i).text(0) for i in range(2)] == ["a > 0", "b > 0 [justified]"]
    detail.tree.setCurrentItem(decision.child(1))
    assert not detail.justify.isEnabled()
    detail.reject()


def test_the_button_waits_for_an_uncovered_line(app_instance: object) -> None:
    from ectt.gui.coverage import Annotation
    from ectt.gui.coveragepanel import CoveragePanel

    panel = CoveragePanel()
    assert not panel.justify.isEnabled()
    panel.show_annotation(Annotation(True, "", ((1, 0, "uncovered"),), "", ()))
    panel.table.selectRow(0)
    assert not panel.justify.isEnabled()  # no project is loaded to write into


def test_the_summary_says_when_a_justification_cannot_be_verified(app_instance: object) -> None:
    from ectt.gui.coverage import annotation_from
    from ectt.gui.coveragepanel import CoveragePanel

    panel = CoveragePanel()
    panel.show_annotation(annotation_from({
        "measured": True, "reason": "", "stale": False, "problems": [], "invalidated": [], "unverifiable": ["J-1"],
        "lines": [{"line_number": 1, "count": 0, "status": "uncovered"}],
    }))
    assert "1 justification(s) not counted: the build behind this coverage cannot be told." in panel.summary.text()

# implements: TOOL-UIX-250, TOOL-UIX-280
"""The Coverage tab, driven without a display (offscreen Qt), on a real project and real gcov documents."""

from __future__ import annotations

import os
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QApplication, QFileDialog

from ectt.gui.coverage import Annotation, annotation_from, unit_choices
from ectt.gui.coveragepanel import CoveragePanel
from ectt.gui.treemodel import load_tree
from tests.rep.test_tree import UNIT, _case, _gcov, _project

ENV = "host"


@pytest.fixture(scope="module")
def app() -> QApplication:
    return QApplication.instance() or QApplication(sys.argv[:1])  # type: ignore[return-value]


@pytest.fixture(autouse=True)
def fresh_log() -> Iterator[None]:
    from ectt.gui.commandlog import LOG

    LOG.clear()
    yield
    LOG.clear()


def _loaded(tmp_path: Path, lines: list[tuple[int, str, int]]) -> tuple[object, object]:
    project = _project(tmp_path, [_case("c.1", "add")])
    _gcov(project, lines)
    tree, why = load_tree(str(project.root))
    assert tree is not None, why
    return project, tree


def test_the_units_offered_are_the_units_the_tree_lists(tmp_path: Path) -> None:
    """verifies: TOOL-UIX-280 - the choices come from the loaded tree, so the engine will accept them."""
    _, tree = _loaded(tmp_path, [(1, "add", 1)])

    choices = unit_choices(tree.node)

    assert choices == {ENV: [UNIT]}


def test_the_panel_shows_the_engine_lines_and_their_status_as_words(app: QApplication, tmp_path: Path) -> None:
    """verifies: TOOL-UIX-250 - each line shows its number, count and a status word; the summary agrees with the tree."""
    _, tree = _loaded(tmp_path, [(1, "add", 5), (2, "sub", 1), (3, "sub", 0)])
    panel = CoveragePanel()
    panel.show_tree(tree)

    assert panel.environment.currentText() == ENV and panel.unit.currentText() == UNIT
    assert panel.summary.text() == (
        "Covered 2 of 3 lines (a line is covered when it ran or part of it ran)."
    )
    assert [panel.table.item(row, 2).text() for row in range(3)] == ["covered", "covered", "uncovered"]
    assert [panel.table.item(row, 0).text() for row in range(3)] == ["1", "2", "3"]


def test_a_justified_line_is_shown_with_its_word(app: QApplication) -> None:
    """verifies: TOOL-UIX-250 - the display of justified is checked now, before the ledger exists (WP-COV-09)."""
    annotation = annotation_from({
        "measured": True, "reason": "", "problems": [], "stale": False,
        "lines": [{"line_number": 4, "count": 0, "status": "justified", "justification_id": "J-1"}],
    })
    panel = CoveragePanel()
    panel.show_annotation(annotation)

    assert panel.table.item(0, 2).text() == "justified"
    assert panel.summary.text().startswith("Covered 0 of 1 lines")


@pytest.mark.parametrize(
    ("reason", "text"),
    [
        ("no_coverage_data", "No coverage was measured for this unit in this environment."),
        ("stale", "The coverage was measured before the source changed. Measure again to see line status."),
        ("source_missing", "The source file of this unit is missing, so its lines cannot be shown."),
    ],
)
def test_a_unit_with_no_status_says_why_and_shows_no_lines(app: QApplication, reason: str, text: str) -> None:
    """verifies: TOOL-UIX-250 - no status is shown, and never zero; each reason has its own message."""
    panel = CoveragePanel()
    panel.show_annotation(Annotation(False, reason, (), "", ()))

    assert panel.table.rowCount() == 0
    assert panel.summary.text() == text


def test_stale_coverage_left_out_is_noted_beside_the_current_lines(app: QApplication) -> None:
    """verifies: TOOL-UIX-250 - the lines are current, and the note says old coverage is not counted."""
    panel = CoveragePanel()
    panel.show_annotation(Annotation(True, "", ((1, 4, "covered"),), "", (), stale=True))

    assert panel.table.rowCount() == 1
    assert panel.summary.text().endswith("Coverage measured before the source changed is left out.")


def test_an_engine_refusal_is_shown_as_text(app: QApplication, tmp_path: Path) -> None:
    """verifies: TOOL-UIX-250 - a real refusal from the engine, through the same call the panel makes."""
    from ectt.gui.coverage import annotate

    project = _project(tmp_path, [_case("c.1", "add")])
    _gcov(project, [(1, "add", 1)])
    answer = annotate(str(project.root), "no-such-environment", UNIT)
    panel = CoveragePanel()
    panel.show_annotation(answer)

    assert not answer.measured and answer.error
    assert panel.summary.text() == answer.error
    assert panel.table.rowCount() == 0


def test_a_missing_report_is_reported_and_nothing_is_opened(
    app: QApplication, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """verifies: TOOL-UIX-250 - the report launch refuses a file that is not there."""
    missing = str(tmp_path / "absent.html")
    opened: list[str] = []
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *args, **kwargs: (missing, ""))
    monkeypatch.setattr(QDesktopServices, "openUrl", lambda url: opened.append(url.toString()) or True)
    panel = CoveragePanel()

    panel.report.click()

    assert panel.message.text() == f"{missing} was not found."
    assert opened == []


def test_an_existing_report_is_opened_in_the_system_browser(
    app: QApplication, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """verifies: TOOL-UIX-250 - a report on disk goes to the system browser."""
    report = tmp_path / "report.html"
    report.write_text("<html></html>", encoding="utf-8")
    opened: list[str] = []
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *args, **kwargs: (str(report), ""))
    monkeypatch.setattr(QDesktopServices, "openUrl", lambda url: opened.append(url.toString()) or True)
    panel = CoveragePanel()

    panel.report.click()

    assert len(opened) == 1 and opened[0].startswith("file:") and opened[0].endswith("report.html")
    assert panel.message.text() == f"{report} was opened in the browser."

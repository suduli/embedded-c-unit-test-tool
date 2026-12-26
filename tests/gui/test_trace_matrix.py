# verifies: TOOL-UIX-310
"""The Traceability tab: the matrix of ``trace-matrix``, from a requirement to its tests, results and source."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import Qt

from ectt.gui.commandlog import LOG
from ectt.gui.window import MainWindow
from tests.cli.test_trace_matrix import A, B, Made, needs_gcc
from tests.gui.test_generate_report import _wait


@pytest.fixture
def window() -> Iterator[MainWindow]:
    made = MainWindow()
    yield made
    made.close()


def _open(window: MainWindow, made: Made, *, analysis: str = "") -> Any:
    assert window.project.open_project(str(made.root)), window.project.status.text()
    window.tree.wait_loaded()
    window.tree.analysis.setText(analysis)
    assert window.tree.load()
    window.show()
    window._show(window.trace)
    _wait(lambda: not window.trace.busy)
    return window.trace


def _refresh(panel: Any, requirements: str) -> None:
    panel.requirements.setText(requirements)
    panel.refresh.click()
    _wait(lambda: not panel.busy)


def _top(panel: Any) -> dict[str, Any]:
    """The top-level items by the first word of their text."""
    items = (panel.tree.topLevelItem(i) for i in range(panel.tree.topLevelItemCount()))
    return {item.text(0).split()[0]: item for item in items}


def _children(item: Any) -> list[Any]:
    return [item.child(i) for i in range(item.childCount())]


def _visible(panel: Any) -> list[str]:
    return [name for name, item in _top(panel).items() if not item.isHidden()]


@needs_gcc
def test_a_requirement_leads_to_its_tests_their_results_and_the_source(tmp_path: Path, window: MainWindow) -> None:
    made = Made(tmp_path)
    made.analyze()
    made.run("host", A, "a")
    made.run("host", B, "b")
    panel = _open(window, made, analysis=made.analysis)
    LOG.clear()

    _refresh(panel, str(made.requirements))

    assert any(entry.argv[0] == "trace-matrix" for entry in LOG.entries())
    answer = made.matrix("--requirements", str(made.requirements), "--analysis", made.analysis)
    top = _top(panel)
    assert [name for name in top if name.startswith("R")] == [row["requirement_id"] for row in answer["rows"]]
    for row in answer["rows"]:
        item = top[row["requirement_id"]]
        assert item.text(1) == row["verdict"]
        assert len([c for c in _children(item) if c.data(0, Qt.ItemDataRole.UserRole)]) == len(row["links"])
    assert (top["R1"].text(0), top["R9"].text(0)) == ("R1  adds", "R9  (not in the requirements file)")
    assert [c.text(0) for c in _children(top["R3"])] == ["no test case is linked"]
    assert [c.text(0) for c in _children(top["Tests"])] == ["c.3 (src/a.c)"]
    assert _children(top["R5"])[0].text(1) == "pass, unreviewed"
    summary = panel.summary.text()
    assert "2 passed, 2 failed, 2 unverified" in summary and "1 requirement(s) with no test" in summary

    (link,) = _children(top["R1"])
    assert [(c.text(0), c.text(1)) for c in _children(link)] == [
        ("host: src/a.c", "pass"), ("other: src/a.c", "not_run")
    ]
    panel.tree.setCurrentItem(_children(link)[0])
    case_line = answer["rows"][0]["links"][0]["locations"][0]["line"]
    assert (panel.source.path, panel.source.line) == ("tests/a.tests", case_line)
    panel.open_source.click()
    assert (panel.source.path, panel.source.line) == (A, 1)
    panel.open_test.click()
    assert panel.source.path == "tests/a.tests"

    panel.show_result.click()
    assert window.output_tabs.currentWidget() is window.results
    row = window.results.rows[window.results.table.currentRow()]
    assert (row.environment, row.unit, row.test) == ("host", A, "c.1")

    panel.tree.setCurrentItem(_children(_children(top["R2"])[0])[0])
    assert "expected 5, got 2" in panel.detail.text()

    panel.filter.setText("R4")
    assert _visible(panel) == ["R4"]
    panel.filter.setText("twice-nothing")
    assert _visible(panel) == []
    panel.filter.setText("")
    assert _visible(panel) == list(_top(panel))
    panel.filter.setText("sub dir")
    assert _visible(panel) == ["R4"]


def test_the_matrix_is_read_again_after_the_tree_and_cleared_with_the_project(
    tmp_path: Path, window: MainWindow
) -> None:
    made = Made(tmp_path)
    panel = _open(window, made)
    assert "cannot be listed" in panel.summary.text()
    assert "R3" not in _top(panel)
    assert not (panel.open_test.isEnabled() or panel.open_source.isEnabled() or panel.show_result.isEnabled())
    assert _top(panel)["R4"].text(0) == "R4"

    made.tests("b", [])
    assert window.tree.load()
    _wait(lambda: not panel.busy)
    assert "R4" not in _top(panel)

    bad = tmp_path / "bad.csv"
    bad.write_text("name\nx\n", encoding="utf-8")
    _refresh(panel, str(bad))
    assert panel.tree.topLevelItemCount() == 0 and "id" in panel.summary.text()

    other = tmp_path / "other"
    other.mkdir()
    assert window.project.create_project(str(other))
    window.tree.wait_loaded()
    _wait(lambda: not panel.busy)
    assert panel.requirements.text() == ""  # it belonged to the project before
    assert not [name for name in _top(panel) if name.startswith("R")]

    window.project.close_project()
    assert panel.tree.topLevelItemCount() == 0


def test_a_requirements_path_is_taken_from_the_project_folder(tmp_path: Path, window: MainWindow) -> None:
    made = Made(tmp_path)
    (made.root / "reqs.txt").write_text("R7: seven\n", encoding="utf-8")
    panel = _open(window, made)

    _refresh(panel, "reqs.txt")

    assert _top(panel)["R7"].text(0) == "R7  seven"


def test_a_hidden_tab_reads_nothing_and_closing_stops_a_read(tmp_path: Path, window: MainWindow) -> None:
    made = Made(tmp_path)
    LOG.clear()
    assert window.project.open_project(str(made.root))
    window.tree.wait_loaded()
    assert not any(entry.argv[0] == "trace-matrix" for entry in LOG.entries())

    window.show()
    window._show(window.trace)
    assert window.trace.busy
    window.close()
    assert not window.trace.busy


def test_the_units_of_the_fixture_are_the_ones_shown(tmp_path: Path, window: MainWindow) -> None:
    panel = _open(window, Made(tmp_path))

    (link,) = _children(_top(panel)["R4"])
    assert link.text(0) == f"c.1 ({B})"


def test_results_that_cannot_be_read_take_the_matrix_away(tmp_path: Path, window: MainWindow) -> None:
    made = Made(tmp_path)
    panel = _open(window, made)
    assert "R1" in _top(panel)
    folder = made.root / "build/ectt/host/results/somewhere"
    folder.mkdir(parents=True)
    (folder / "inputs.json").write_text("{", encoding="utf-8")

    panel.refresh.click()
    _wait(lambda: not panel.busy)

    assert panel.tree.topLevelItemCount() == 0 and "no matrix" in panel.summary.text()


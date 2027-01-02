# verifies: TOOL-UIX-260
"""Condition detail from the Coverage tab: which outcomes of which condition no test has shown."""

from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QTreeWidgetItem

from ectt.cov import measure_mcdc, read_gcov_document
from ectt.gui.mcdcdetail import McdcDetail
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

FIXTURES = Path(__file__).parents[1] / "cov" / "fixtures" / "gcc14"


@dataclass(frozen=True)
class _Condition:
    expression: str
    constant: bool = False
    negated: bool = False


@dataclass(frozen=True)
class _Decision:
    function: str
    line: int
    expression: str
    conditions: tuple[_Condition, ...]
    kind: str = "if"

    @property
    def start_line(self) -> int:
        return self.line

    @property
    def end_line(self) -> int:
        return self.line


def _measurement(decisions: tuple[_Decision, ...] | None = None) -> dict[str, Any]:
    document = read_gcov_document((FIXTURES / "mcdc.gcov.json").read_bytes())
    return measure_mcdc(document, "mcdc.c", decisions=decisions).to_dict()


def _rows(dialog: McdcDetail) -> list[tuple[str, list[tuple[str, str, str]]]]:
    def cells(item: QTreeWidgetItem) -> tuple[str, str, str]:
        return item.text(0), item.text(1), item.text(2)

    top = [dialog.tree.topLevelItem(i) for i in range(dialog.tree.topLevelItemCount())]
    return [(item.text(0), [cells(item.child(n)) for n in range(item.childCount())]) for item in top]


def test_only_partly_covered_decisions_are_listed_with_each_outcome_as_a_word(app_instance: QApplication) -> None:
    data = _measurement()
    partial = [d for d in data["decisions"] if d["covered"] < 2 * len(d["conditions"])]
    assert len(partial) == len(data["decisions"])
    partial.pop()
    data["decisions"][-1]["covered"] = 2 * len(data["decisions"][-1]["conditions"])  # one fully covered
    full = 1
    first = data["decisions"].index(partial[0])
    data["decisions"][first]["conditions"][0].update(seen_true=True, seen_false=False)
    dialog = McdcDetail()

    dialog.show_measurement(data)

    rows = _rows(dialog)
    assert len(rows) == len(partial) + len(data["unmeasured"])
    assert rows[0][1][0][1:] == ("shown", "NOT shown")
    assert "masking" in dialog.summary.text() and f"{full} fully covered" in dialog.summary.text()


def test_without_an_analysis_the_direction_is_unknown_not_unexercised(app_instance: QApplication) -> None:
    dialog = McdcDetail()

    dialog.show_measurement(_measurement())

    cells = [cell for _name, children in _rows(dialog) for child in children for cell in child[1:]]
    assert cells and set(cells) == {"unknown"}
    assert "analysis" in dialog.summary.text()


def test_a_decision_without_a_record_is_listed_with_its_reason(app_instance: QApplication) -> None:
    lost = _Decision("nowhere", 900, "p && q", (_Condition("p"), _Condition("q")))
    dialog = McdcDetail()

    dialog.show_measurement(_measurement((lost,)))

    assert any("p && q" in name and "not measured" in name for name, _children in _rows(dialog))


def test_an_unmeasured_unit_says_why(app_instance: QApplication) -> None:
    dialog = McdcDetail()

    dialog.show_measurement(measure_mcdc(None, "a.c", unavailable_reason="mcdc_not_available").to_dict())

    assert not dialog.tree.topLevelItemCount() and "mcdc_not_available" in dialog.summary.text()


def _gcc_14() -> bool:
    if shutil.which("gcc") is None:
        return False
    version = subprocess.run(["gcc", "-dumpversion"], capture_output=True, text=True, check=False).stdout
    return int(version.split(".")[0] or 0) >= 14


@needs_gcc
@pytest.mark.skipif(not _gcc_14(), reason="needs GCC 14 (-fcondition-coverage)")
def test_from_the_coverage_tab_the_last_run_shows_what_is_left_to_test(
    made: tuple[Any, Path, str],  # noqa: F811
) -> None:
    window, root, analysis = made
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
    assert window.coverage.conditions.isEnabled()

    window.coverage.conditions.click()
    dialog = window.coverage.detail
    _wait(lambda: not dialog.busy)

    ((decision, conditions),) = _rows(dialog)
    assert "a > 0 && b > 0" in decision and "add" in decision
    assert [c[0] for c in conditions] == ["a > 0", "b > 0"]
    assert any("NOT shown" in c[1:] for c in conditions)
    QTest.keyClick(dialog, Qt.Key.Key_Escape)
    assert not dialog.isVisible()


def test_the_button_waits_for_measured_coverage(app_instance: QApplication) -> None:
    from ectt.gui.coveragepanel import CoveragePanel

    assert not CoveragePanel().conditions.isEnabled()


@needs_gcc
def test_without_coverage_the_detail_says_why(made: tuple[Any, Path, str]) -> None:  # noqa: F811
    window, _root, _analysis = made
    assert window.tree.load()
    dialog = McdcDetail()

    dialog.read(window.tree.tree, "host", UNIT)

    assert not dialog.busy and "no coverage" in dialog.summary.text().lower()


def test_closing_the_window_stops_a_read_still_running(app_instance: QApplication) -> None:
    from ectt.gui.window import MainWindow

    window = MainWindow()
    stopped: list[bool] = []
    dialog = window.coverage.detail = McdcDetail(window.coverage)
    dialog.finished.connect(lambda _result: stopped.append(True))  # finishing cancels its process

    assert window.close()

    assert stopped and window.coverage.detail is None

# verifies: TOOL-UIX-130
"""A Tree run of an environment with line coverage shows the figure in the tree (#496)."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from dataclasses import replace
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from ectt.gui.window import MainWindow
from ectt.prj.environments import read_environment, update_environment
from tests.rep.test_tree import CALC, UNIT, _case, _project


@pytest.fixture(scope="module")
def app() -> QApplication:
    return QApplication.instance() or QApplication(sys.argv[:1])  # type: ignore[return-value]


def test_a_tree_run_with_line_coverage_shows_the_figure(app: QApplication, tmp_path: Path) -> None:
    if shutil.which("gcc") is None:
        pytest.skip("needs gcc on PATH")
    root = tmp_path / "project dir"
    project = _project(root, [_case("c.1", "add")])
    (root / UNIT).write_text('#include "calc.h"\nint add(int a) { return a; }\n', encoding="utf-8")
    (root / UNIT).with_suffix(".h").write_text("int add(int a);\n", encoding="utf-8")
    update_environment(project, replace(read_environment(project, "host"), coverage="line"))
    compdb = tmp_path / "compile_commands.json"
    compdb.write_text(
        json.dumps([{"directory": str(root), "file": UNIT, "arguments": ["gcc", "-c", UNIT]}]), encoding="utf-8"
    )
    subprocess.run(
        [sys.executable, "-m", "ectt.cli", "analyze", "--compdb", str(compdb), "--root", str(root),
         "--output", str(tmp_path / "analysis")],
        check=True, capture_output=True,
    )

    window = MainWindow()
    panel = window.tree
    assert window.project.open_project(str(root))
    panel.analysis.setText(str(tmp_path / "analysis" / "analysis.json"))
    assert panel.load()
    for row in panel.model.findItems("", Qt.MatchFlag.MatchContains | Qt.MatchFlag.MatchRecursive):
        if row.data(Qt.ItemDataRole.UserRole) == CALC:
            panel.view.setCurrentIndex(row.index())
    assert panel.selected_id() == CALC

    panel.run()
    deadline = time.monotonic() + 120
    while time.monotonic() < deadline and "Run finished." not in panel.console.toPlainText():
        app.processEvents()
        time.sleep(0.02)

    console = panel.console.toPlainText()
    assert "Run finished." in console and "--coverage" in console, console
    assert panel.tree is not None
    unit = next(node for node in panel.tree.node.walk() if node.kind == "unit")
    assert unit.total > 0 and unit.covered == unit.total, console

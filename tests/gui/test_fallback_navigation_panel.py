# implements: TOOL-PAR-130, TOOL-UIX-090
"""The Scope tab lists the functions of a file that did not parse, and opens them (plan 4.5, issue #501)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication

from ectt.gui.engine import call
from ectt.gui.environments import ProjectSession
from ectt.gui.scopepanel import ScopePanel
from ectt.gui.window import MainWindow


@pytest.fixture(scope="module")
def app() -> QApplication:
    return QApplication.instance() or QApplication(sys.argv[:1])  # type: ignore[return-value]


def test_functions_of_a_failed_file_are_listed_and_open_at_their_line(app: QApplication, tmp_path: Path) -> None:
    root = tmp_path / "my project"
    project = ProjectSession()
    assert project.create(str(root)).ok
    (root / "good.c").write_text("int fine(void) { return 0; }\n", encoding="utf-8")
    (root / "bad.c").write_text('#include "missing.h"\n\nint here(void) { return 0; }\n', encoding="utf-8")
    database = tmp_path / "compile_commands.json"
    database.write_text(json.dumps(
        [{"directory": str(root), "file": name, "arguments": ["gcc", "-c", name]} for name in ("good.c", "bad.c")]
    ), encoding="utf-8")
    call(["analyze", "--compdb", str(database), "--root", str(root), "--output", str(tmp_path / "out")])

    panel = ScopePanel(project)
    assert panel.navigation.isHidden()
    assert panel.load_analysis(str(tmp_path / "out" / "analysis.json"))
    assert not panel.navigation.isHidden()
    assert [panel.functions.item(i).text() for i in range(panel.functions.count())] == ["here — bad.c:3"]

    panel.functions.setCurrentRow(0)
    assert (panel.source.path, panel.source.line) == ("bad.c", 3)

    project.close()  # without the project there is nowhere to read the files from
    panel.refresh()
    assert panel.navigation.isHidden()


def test_a_unit_path_outside_the_project_is_not_read(app: QApplication, tmp_path: Path) -> None:
    project = ProjectSession()
    assert project.create(str(tmp_path / "p")).ok
    (tmp_path / "outside.c").write_text("int secret(void) { return 0; }\n", encoding="utf-8")
    panel = ScopePanel(project)
    panel.session.analysis, panel.session.failed = "x.json", ["../outside.c"]
    assert panel.session.navigation(project.root) == []


def test_the_list_follows_the_project_the_window_has_open(app: QApplication, tmp_path: Path) -> None:
    root, other = tmp_path / "p", tmp_path / "other"
    for folder in (root, other):
        assert ProjectSession().create(str(folder)).ok
    (root / "bad.c").write_text('#include "missing.h"\nint here(void) { return 0; }\n', encoding="utf-8")
    database = tmp_path / "compile_commands.json"
    database.write_text(
        json.dumps([{"directory": str(root), "file": "bad.c", "arguments": ["gcc", "-c", "bad.c"]}]), encoding="utf-8"
    )
    call(["analyze", "--compdb", str(database), "--root", str(root), "--output", str(tmp_path / "out")])
    window = MainWindow()
    assert window.scope.load_analysis(str(tmp_path / "out" / "analysis.json"))  # before any project is open
    assert window.scope.functions.count() == 0

    assert window.project.session.open(str(root)).ok
    window.project.changed.emit()
    assert window.scope.functions.count() == 1

    assert window.project.session.open(str(other)).ok
    window.project.changed.emit()
    assert window.scope.functions.count() == 0

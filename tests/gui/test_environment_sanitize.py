# implements: TOOL-UIX-070, TOOL-EXE-090
"""The environment form's sanitizer checkbox reaches the file and the run (plan 4.6, issue #505)."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication

from ectt.gui.environments import EnvironmentForm, ProjectSession
from ectt.gui.projectpanel import EnvironmentDialog
from ectt.gui.treemodel import RunUnit, load_tree
from ectt.rep.tree import unit_key


@pytest.fixture(scope="module")
def app() -> QApplication:
    return QApplication.instance() or QApplication(sys.argv[:1])  # type: ignore[return-value]


@pytest.mark.parametrize("on", [True, False])
def test_the_checkbox_is_saved_and_passed_to_the_build(app: QApplication, tmp_path: Path, on: bool) -> None:
    root = tmp_path / "p"
    session = ProjectSession()
    assert session.create(str(root), source_roots=["src"]).ok
    (root / "src").mkdir()
    (root / "src" / "a.c").write_text("int f(void) { return 0; }\n", encoding="utf-8")

    dialog = EnvironmentDialog(EnvironmentForm(name="a", sources_text="src/a.c"), editing=False)
    dialog.sanitize.setChecked(on)
    assert session.save(dialog.form(), existing=False).ok

    (entry,) = session.environments()
    again = EnvironmentForm.from_environment(entry["environment"])  # type: ignore[arg-type]
    assert EnvironmentDialog(again, editing=True).sanitize.isChecked() is on

    tree, why = load_tree(str(root))
    assert tree is not None, why
    harness = tree.output / "a" / "generated"
    run = RunUnit("a", "src/a.c", (), ())
    built = harness / unit_key("src/a.c") / "a"
    built.mkdir(parents=True)
    (built / "harness.c").write_text("", encoding="utf-8")
    (commands, why) = run.commands(tree)
    assert why == ""
    flag = ["--sanitize", "address,undefined"]
    assert any(commands[-1][i:i + 2] == flag for i in range(len(commands[-1]))) is on

# verifies: TOOL-UIX-030, TOOL-UIX-130
"""Running a unit that needs stubs from the window (#497). Real engine, libclang and gcc."""

from __future__ import annotations

import shutil
import time
from pathlib import Path

import pytest

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication

from ectt.gui.window import MainWindow
from ectt.prj.environments import (
    ENVIRONMENT_FRAMEWORKS,
    Environment,
    create_environment,
)
from ectt.prj.project import Project
from ectt.tcm.datacases import (
    DataDrivenTestCase,
    StubSpec,
    TestCaseExpected,
    TestCaseInputs,
    TestCasesFile,
    refresh_digest,
    save_test_cases_file,
)
from tests.cli.stub_project import UNIT, analyzed

pytestmark = pytest.mark.skipif(shutil.which("gcc") is None, reason="needs gcc on PATH")

HEADER = "#ifndef DEP_H\n#define DEP_H\nint get_value(int key);\n#endif\n"
CODE = '#include "dep.h"\nint calc(int a) { return get_value(a) + 1; }\n'


def _project(
    tmp_path: Path, stubbed: bool, code: str = CODE, header: str = HEADER, stub: StubSpec | None = None,
    more: dict[str, str] | None = None,
) -> Path:
    root = analyzed(tmp_path, code, header, more)
    stubs = (stub,) if stub else ((StubSpec(name="get_value", mode="fixed", returns=("5",)),) if stubbed else ())
    project = Project.create(root, name="Demo")
    create_environment(project, Environment("host", "gcc", "host", ENVIRONMENT_FRAMEWORKS[0], sources=(UNIT,)))
    case = DataDrivenTestCase(
        case_id="c.1", unit=UNIT, function="calc",
        inputs=TestCaseInputs(parameters={"a": "1"}),
        expected=TestCaseExpected(return_value="6" if stubbed else "1"),
        stubs=stubs,
    )
    (root / "tests").mkdir()
    save_test_cases_file(TestCasesFile("1", (refresh_digest(case),)), root / "tests" / "calc.tests")
    return root


def _run(
    app: QApplication, tmp_path: Path, root: Path, answer: bool, window: MainWindow | None = None
) -> tuple[MainWindow, list[list[str]]]:
    window = window or MainWindow()
    panel = window.tree
    asked: list[list[str]] = []

    def confirm(units: list[str]) -> bool:
        asked.append(units)
        return answer

    panel.confirm_stubs = confirm
    panel.analysis.setText(str(tmp_path / "ana" / "analysis.json"))
    assert window.project.open_project(str(root)) and panel.load()
    panel.view.setCurrentIndex(panel.model.index(0, 0))
    panel.run_all()
    deadline = time.monotonic() + 120
    while time.monotonic() < deadline and panel.running:
        app.processEvents()
        time.sleep(0.02)
    assert not panel.running and panel.wait_loaded()
    return window, asked


def _folder(root: Path) -> Path:
    (found,) = (root / "build" / "ectt" / "host" / "generated").glob("*/calc")
    return found


@pytest.mark.parametrize("stubbed", [True, False])
def test_a_unit_that_needs_stubs_is_generated_after_asking_and_runs(
    app_instance: QApplication, tmp_path: Path, stubbed: bool
) -> None:
    root = _project(tmp_path, stubbed)

    window, asked = _run(app_instance, tmp_path, root, True)

    assert len(asked) == 1 and "get_value" in asked[0][0]
    assert (_folder(root) / "stubs.c").is_file()
    assert window.tree.tree is not None
    counts = window.tree.tree.node.counts
    assert counts["pass"] == 1, (str(counts), window.tree.tree.problems,
        window.tree.console.toPlainText()
    )
    # The second run does not ask again: the harness records its stubs.
    window.tree.run_all()
    deadline = time.monotonic() + 120
    while time.monotonic() < deadline and (window.tree.running or window.tree.loading):
        app_instance.processEvents()
        time.sleep(0.02)
    assert len(asked) == 1


def test_declining_writes_no_stubs(app_instance: QApplication, tmp_path: Path) -> None:
    root = _project(tmp_path, True)

    window, asked = _run(app_instance, tmp_path, root, False)

    assert asked and not (root / "build" / "ectt" / "host" / "generated").exists()
    assert "stubs" in window.tree.console.toPlainText()


def test_a_hand_written_stubs_file_is_kept_byte_for_byte(app_instance: QApplication, tmp_path: Path) -> None:
    root = _project(tmp_path, False)
    _window, _asked = _run(app_instance, tmp_path, root, True)
    folder = _folder(root)
    (folder / "generate.json").unlink()  # a harness whose stubs a person wrote has no record
    mine = b"/* mine */\r\nint get_value(int key) { return key; }\r\n"
    (folder / "stubs.c").write_bytes(mine)

    _window, asked = _run(app_instance, tmp_path, root, True)

    assert not asked and (folder / "stubs.c").read_bytes() == mine


@pytest.mark.parametrize("direct", [True, False])
def test_a_type_of_the_stubs_header_is_taken_from_it_and_a_deeper_clash_is_explained(
    app_instance: QApplication, tmp_path: Path, direct: bool
) -> None:
    point = "struct pt { int x; };\n"
    holds = point if direct else '#include "point.h"\n'
    header = f"#ifndef D\n#define D\n{holds}struct pt get_point(void);\nvoid put(struct pt p);\n#endif\n"
    code = '#include "dep.h"\nint calc(int a) { put(get_point()); return a; }\nstruct pt mine(struct pt p) { return p; }\n'
    root = _project(tmp_path, False, code, header, StubSpec(name="put", mode="default", expect_calls="1"),
                    {"point.h": f"#ifndef P\n#define P\n{point}#endif\n"})
    refused: list[str] = []

    window = MainWindow()
    window.tree.refused.connect(refused.append)
    # GCC 15 defaults to C23, which accepts the same struct defined twice: ask for the older rule.
    window.tree.cflags.setText('["-std=gnu17"]')
    _window, _asked = _run(app_instance, tmp_path, root, True, window)

    if direct:
        assert not refused and window.tree.tree is not None
        assert window.tree.tree.node.counts["pass"] == 1, window.tree.console.toPlainText()
        return
    assert any("no header of its own" in text and "src/calc.h" in text for text in refused), (
        refused, window.tree.console.toPlainText()
    )

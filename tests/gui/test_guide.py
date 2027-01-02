# verifies: TOOL-UIX-030, TOOL-UIX-110, TOOL-UIX-150, TOOL-UIX-170
"""The guided page, used as a person does: clicks and typing on what is visible, from a folder that is no project."""

from __future__ import annotations

import json
import shutil
import time
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("clang.cindex")

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QAbstractButton,
    QApplication,
    QComboBox,
    QFileDialog,
    QLineEdit,
    QMessageBox,
    QSpinBox,
)

from ectt.gui import settings
from ectt.gui.guide import path_states
from ectt.gui.window import MainWindow
from ectt.prj.environments import (
    ENVIRONMENT_FRAMEWORKS,
    Environment,
    create_environment,
)
from ectt.prj.project import Project
from ectt.tcm.datacases import (
    DataDrivenTestCase,
    TestCaseExpected,
    TestCaseInputs,
    TestCasesFile,
    refresh_digest,
    save_test_cases_file,
)

pytestmark = pytest.mark.skipif(shutil.which("gcc") is None, reason="needs gcc")

HEADER = """#ifndef MOTOR_H
#define MOTOR_H
#include <stdint.h>
#include "types.h"
extern int fault_count;
int read_sensor(int id);
#endif
"""
TYPES = """#pragma once
#include <stdint.h>
typedef enum { MODE_OFF, MODE_SLOW, MODE_FAST } Mode;
typedef struct { int16_t speed; uint8_t gear; } Motor;
"""
SOURCE = """#include "motor.h"
int fault_count = 0;
static int half(int value) { return value / 2; }
int clamp(int value, int low)
{
    if (value < low) {
        return low;
    }
    return value;
}
int speed_for(Mode mode)
{
    switch (mode) {
    case MODE_SLOW:
        return 10;
    default:
        fault_count++;
        return -1;
    }
}
void total(const int16_t *samples, int count, int *out)
{
    *out = 0;
    for (int i = 0; i < count; i++) {
        *out += samples[i];
    }
}
int drive(Motor motor) { return half(motor.speed) * motor.gear; }
float scale(float x) { return x / 3.0f; }
int share(int parts) { return 100 / parts; }
int sensed(int id) { return read_sensor(id) + 1; }
"""


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    root = tmp_path / "code"
    (root / "include").mkdir(parents=True)
    (root / "src").mkdir()
    (root / "include" / "motor.h").write_text(HEADER, encoding="utf-8")
    (root / "include" / "types.h").write_text(TYPES, encoding="utf-8")
    (root / "src" / "motor.c").write_text(SOURCE, encoding="utf-8")
    return root


@pytest.fixture
def window(app_instance: object) -> Iterator[MainWindow]:
    settings.store().remove("all_tools")  # as on the first start
    made = MainWindow()
    made.resize(1024, 640)
    made.show()
    yield made
    made.guide.touched = False  # a test that failed half way must not wait for an answer
    made.close()


def _until(done: Callable[[], bool], seconds: float = 60) -> None:
    end = time.monotonic() + seconds
    while not done():
        assert time.monotonic() < end, "it did not happen"
        QApplication.processEvents()
        time.sleep(0.005)
    QApplication.processEvents()


def _settled(window: MainWindow) -> None:
    guide = window.guide
    _until(lambda: not guide.busy and not window.tree.loading and guide._annotating is None and guide._then is None)


def _click(button: QAbstractButton) -> None:
    assert button.isVisible() and button.isEnabled(), button.text()
    QTest.mouseClick(button, Qt.MouseButton.LeftButton)


def _open(window: MainWindow, folder: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *_a, **_k: str(folder))
    _click(window.guide.open_button if window.guide.open_button.isVisible() else window.guide.folder)
    _settled(window)


def _choose(window: MainWindow, name: str) -> None:
    view = window.guide.list
    item = next(view.item(i) for i in range(view.count()) if view.item(i).text().split()[0] == name)
    view.scrollToItem(item)
    QTest.mouseClick(view.viewport(), Qt.MouseButton.LeftButton, pos=view.visualItemRect(item).center())
    QApplication.processEvents()


def _enter(window: MainWindow, key: tuple[str, str, str], text: str) -> None:
    editor = window.guide.editors[key]
    window.guide.form_area.ensureWidgetVisible(editor)
    assert editor.isVisible() and editor.isEnabled()
    editor.setFocus()
    if isinstance(editor, QComboBox):
        QTest.keyClicks(editor, text)
        editor.activated.emit(editor.currentIndex())  # typing in a closed list changes it without this signal
    else:
        assert isinstance(editor, (QLineEdit, QSpinBox))
        editor.selectAll()
        QTest.keyClicks(editor, text)
        if isinstance(editor, QSpinBox):
            QTest.keyClick(editor, Qt.Key.Key_Return)
    QApplication.processEvents()


def _run(window: MainWindow) -> tuple[str, str]:
    _click(window.guide.run_button)
    _settled(window)
    return window.guide.notice.title.text(), window.guide.notice.text.text()


def test_from_a_folder_to_a_failing_then_a_passing_test_and_back_again(
    window: MainWindow, folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    guide, source = window.guide, (folder / "src" / "motor.c").read_bytes()
    assert guide.step == "open" and not window.tabs.isVisible() and not window.docks["tree"].isVisible()
    _open(window, folder, monkeypatch)
    assert guide.step == "choose" and window.tree.tree is not None
    _choose(window, "clamp")
    assert guide.step == "fill" and not guide.run_button.isEnabled() and "value" in guide.why.text()
    _enter(window, ("parameters", "value", ""), "5")
    _enter(window, ("parameters", "low", ""), "0")
    _enter(window, ("return", "", ""), "99")
    title, text = _run(window)
    assert title == "Failed" and "expected 99, got 5" in text and guide.step == "result"
    assert "got 5" in guide._notes["return", "", ""][0].text()  # the same verdict at the box itself
    _enter(window, ("return", "", ""), "5")
    assert guide.step == "fill" and not guide.notice.isVisible()  # the old result is not about this value
    title, text = _run(window)
    assert title.startswith("Passed") and "if (value < low)" in text  # one way only, and it says so
    assert guide.list.currentItem().text().startswith("clamp  1 passed")
    _click(guide.notice.button)
    _enter(window, ("parameters", "value", ""), "-3")
    _enter(window, ("return", "", ""), "0")
    title, text = _run(window)
    assert title.startswith("Passed") and "Every way" in text and "1 of 1 done" in guide.paths_title.text()
    window.close()
    assert (folder / "src" / "motor.c").read_bytes() == source

    again = MainWindow()
    again.show()
    _click(again.guide.last_button)
    _settled(again)
    _choose(again, "clamp")
    assert again.guide.case_box.count() == 2 and "PASS" in again.guide.case_box.currentText()
    again.close()


def test_each_kind_of_declaration_gets_its_own_boxes_and_runs(
    window: MainWindow, folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    guide = window.guide
    _open(window, folder, monkeypatch)
    _choose(window, "speed_for")  # enum: a list of its names
    assert isinstance(guide.editors["parameters", "mode", ""], QComboBox)
    _enter(window, ("parameters", "mode", ""), "MODE_FAST")
    _enter(window, ("globals", "fault_count", ""), "4")
    _enter(window, ("expected_globals", "fault_count", ""), "5")
    assert _run(window)[0].startswith("Passed: 1")

    _choose(window, "total")  # pointers: a length and that many boxes; const is not asked back
    _enter(window, ("parameters", "samples", ""), "2")
    for key, text in ((("parameters", "samples", "[0]"), "3"), (("parameters", "samples", "[1]"), "4"),
                      (("parameters", "count", ""), "2"), (("parameters", "out", "[0]"), "0"),
                      (("expected_out_parameters", "out", "[0]"), "7")):
        _enter(window, key, text)
    assert not any(k[0] == "return" or (k[0] == "expected_out_parameters" and k[1] == "samples") for k in guide.editors)
    assert _run(window)[0].startswith("Passed: 1")
    _enter(window, ("expected_out_parameters", "out", "[0]"), "8")
    assert "got 7" in _run(window)[1]
    assert "got 7" in guide._notes["expected_out_parameters", "out", "[0]"][0].text()

    _choose(window, "drive")  # struct: one box for each member
    _enter(window, ("parameters", "motor", ".speed"), "10")
    _enter(window, ("parameters", "motor", ".gear"), "300")
    assert not guide.run_button.isEnabled() and "300" in guide.why.text() + guide._notes["parameters", "motor", ".gear"][0].text()
    _enter(window, ("parameters", "motor", ".gear"), "3")
    _enter(window, ("return", "", ""), "15")
    assert _run(window)[0].startswith("Passed: 1")


def test_a_float_has_a_tolerance_and_an_outside_call_gets_an_answer(
    window: MainWindow, folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _open(window, folder, monkeypatch)
    _choose(window, "scale")
    _enter(window, ("parameters", "x", ""), "1.0")
    _enter(window, ("return", "", ""), "0.333")
    assert _run(window)[0].startswith("Passed: 1")
    _enter(window, ("tolerances", "", ""), "0.0001")
    assert _run(window)[0] == "Failed"
    _choose(window, "sensed")
    _enter(window, ("parameters", "id", ""), "1")
    _enter(window, ("stubs", "read_sensor", ""), "41")
    _enter(window, ("return", "", ""), "42")
    assert _run(window)[0].startswith("Passed: 1")


def test_a_project_made_earlier_keeps_its_flags_and_its_one_test_file(
    window: MainWindow, folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    unit = "src/motor.c"
    source = folder / "src" / "motor.c"
    source.write_text(SOURCE + "int limit(int x) { return x + LIMIT; }\n", encoding="utf-8")  # only the flags define it
    entry = {"directory": str(folder), "file": unit, "arguments": ["gcc", "-DLIMIT=7", "-Iinclude", "-c", unit]}
    (folder / "compile_commands.json").write_text(json.dumps([entry]), encoding="utf-8")
    project = Project.create(folder, name="Earlier")
    create_environment(project, Environment("host", "gcc", "host", ENVIRONMENT_FRAMEWORKS[0], sources=(unit,)))
    case = DataDrivenTestCase(
        case_id="old.one", unit=unit, function="clamp", inputs=TestCaseInputs(parameters={"value": "5", "low": "0"}),
        expected=TestCaseExpected(return_value="5"), stubs=(),
    )
    (folder / "tests").mkdir()
    mine = folder / "tests" / "my own name.tests"
    save_test_cases_file(TestCasesFile("1", (refresh_digest(case),)), mine)

    _open(window, folder, monkeypatch)
    _choose(window, "clamp")
    guide = window.guide
    assert guide.case == "old.one" and guide.editors["parameters", "value", ""].text() == "5"
    _choose(window, "limit")  # no test yet, in a unit that has a test file
    _enter(window, ("parameters", "x", ""), "1")
    _enter(window, ("return", "", ""), "8")
    assert _run(window)[0].startswith("Passed: 1")
    assert list(folder.rglob("*.tests")) == [mine]
    assert "old.one" in mine.read_text(encoding="utf-8")


def test_a_crash_does_not_mark_a_value_as_expected(
    window: MainWindow, folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _open(window, folder, monkeypatch)
    _choose(window, "share")
    _enter(window, ("parameters", "parts", ""), "0")
    _enter(window, ("return", "", ""), "1")
    title, _text = _run(window)
    assert title and title != "Failed" and not title.startswith("Passed")
    assert "as expected" not in window.guide._notes["return", "", ""][0].text()


def test_a_keyword_shows_only_the_functions_that_use_it_and_static_leads_to_a_caller(
    window: MainWindow, folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    guide = window.guide
    _open(window, folder, monkeypatch)

    def shown() -> list[str]:
        return [guide.list.item(i).text().split()[0] for i in range(guide.list.count())]

    words = {guide.words.item(i).text().split()[0]: guide.words.item(i) for i in range(1, guide.words.count())}
    for word, functions in (("switch", ["speed_for"]), ("for", ["total"]), ("struct", ["drive"]), ("static", ["half"])):
        QTest.mouseClick(guide.words.viewport(), Qt.MouseButton.LeftButton,
                         pos=guide.words.visualItemRect(words[word]).center())
        assert shown() == functions and guide.meaning.text().startswith(word)
    _choose(window, "half")
    assert "static" in guide.notice.title.text() and not guide.run_button.isVisible()
    _click(guide.notice.button)
    assert guide.entry is not None and guide.entry["name"] == "drive"


def test_what_cannot_be_opened_says_what_to_do(
    window: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    guide, empty = window.guide, tmp_path / "empty"
    empty.mkdir()
    _open(window, empty, monkeypatch)
    assert guide.welcome_notice.isVisible() and str(empty) in guide.welcome_notice.text.text()
    assert not any(empty.iterdir())  # a wrong folder is not turned into a project
    broken = tmp_path / "broken"
    broken.mkdir()
    (broken / "a.c").write_text('#include "nothere.h"\nint f(void) { return 1; }\n', encoding="utf-8")
    _open(window, broken, monkeypatch)
    assert "nothere.h" in guide.welcome_notice.text.text()
    (broken / "b.c").write_text("int g(void) { return 1; }\nint main(void) { return g(); }\n", encoding="utf-8")
    _open(window, broken, monkeypatch)
    assert guide.step == "choose" and "nothere.h" in guide.notice.text.text()  # the other file can be tested
    _choose(window, "g")
    assert "main" in guide.notice.title.text() and not guide.run_button.isVisible()


def test_code_edited_after_it_was_read_is_read_again_before_the_run(
    window: MainWindow, folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _open(window, folder, monkeypatch)
    _choose(window, "clamp")
    _enter(window, ("parameters", "value", ""), "5")
    _enter(window, ("parameters", "low", ""), "0")
    _enter(window, ("return", "", ""), "6")
    source = folder / "src" / "motor.c"
    source.write_text("\n\n" + SOURCE.replace("return value;", "return value + 1;"), encoding="utf-8")
    _click(window.guide.run_button)
    _until(lambda: window.guide.step == "result")
    _settled(window)
    assert window.guide.notice.title.text().startswith("Passed")


def test_unsaved_values_are_asked_about_and_all_tools_is_remembered(
    window: MainWindow, folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _open(window, folder, monkeypatch)
    _choose(window, "clamp")
    asked: list[str] = []
    answers = [QMessageBox.StandardButton.Cancel, QMessageBox.StandardButton.Discard]
    monkeypatch.setattr(QMessageBox, "exec", lambda box: asked.append(box.text()) or answers.pop(0))
    _choose(window, "speed_for")  # nothing typed: nothing to ask
    _choose(window, "clamp")
    assert asked == []
    _enter(window, ("parameters", "value", ""), "5")
    tools = window.actions_by_name["all_tools"]
    tools.trigger()
    assert len(asked) == 1 and not window.all_tools and not tools.isChecked()
    tools.trigger()
    assert window.all_tools and window.tabs.isVisible() and window.docks["tree"].isVisible()
    assert settings.flag("all_tools")
    tools.trigger()
    _settled(window)
    assert window.guide.isVisible() and window.guide.entry is not None and window.guide.entry["name"] == "clamp"


def test_a_label_is_judged_by_the_first_counted_line_after_it() -> None:
    paths = [{"keyword": "case", "text": "A", "line": 2}, {"keyword": "case", "text": "B", "line": 3},
             {"keyword": "default", "text": "", "line": 5}, {"keyword": "if", "text": "x", "line": 7}]
    rows = [(1, 1, "covered"), (4, 1, "covered"), (6, 0, "uncovered"), (7, 1, "covered"), (20, 1, "covered")]
    assert path_states(paths, 9, rows, {7}) == ["shared", "done", "waiting", "partly"]
    assert path_states(paths, 9, rows) == ["shared", "done", "waiting", "done"]
    assert path_states(paths, 9, [(20, 1, "covered")]) == ["unknown"] * 4

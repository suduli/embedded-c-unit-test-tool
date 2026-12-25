# verifies: TOOL-UIX-200
"""The C source tab: hand-written test code opened, highlighted, edited and saved without losing its bytes."""

from __future__ import annotations

import shutil
import time
from pathlib import Path

import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import QModelIndex, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox

from ectt.gui.ceditor import CEditorPanel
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
from tests.cli.stub_project import UNIT, analyzed

_Buttons = QMessageBox.StandardButton


def _panel(root: Path, units: tuple[str, ...] = ()) -> CEditorPanel:
    return CEditorPanel(lambda: str(root), lambda: units)


def _answer(monkeypatch: pytest.MonkeyPatch, button: QMessageBox.StandardButton) -> list[str]:
    asked: list[str] = []

    def question(_parent: object, _title: str, text: str, *_rest: object) -> QMessageBox.StandardButton:
        asked.append(text)
        return button

    monkeypatch.setattr(QMessageBox, "question", question)
    return asked


def _type_at_end(panel: CEditorPanel, text: str) -> None:
    cursor = panel.editor.textCursor()
    cursor.movePosition(cursor.MoveOperation.End)
    cursor.insertText(text)


@pytest.mark.parametrize(
    "data",
    [
        b"int a;\nint b;\n",
        b"int a;\r\nint b;\r\n",
        b"\xef\xbb\xbfint a;\r\n",
        b"/* caf\xe9 \xa0 */\nint a;\n",  # latin-1, not UTF-8
        "/* \u00a0 no-break space, café */\nint a;".encode(),  # no final newline
    ],
    ids=["lf", "crlf", "bom", "latin-1", "nbsp-no-final-newline"],
)
def test_a_saved_file_keeps_its_line_endings_and_encoding(tmp_path: Path, data: bytes) -> None:
    folder = tmp_path / "a folder é"
    folder.mkdir()
    path = folder / "test_a.c"
    path.write_bytes(data)
    panel = _panel(tmp_path)

    assert panel.open_path(path)
    assert not panel.save_button.isEnabled()
    _type_at_end(panel, "x")
    assert panel.save_button.isEnabled()
    assert panel.save()

    assert path.read_bytes() == data + b"x"


def test_lines_are_numbered_and_coloured_and_stay_so_after_an_edit(tmp_path: Path) -> None:
    path = tmp_path / "test_a.c"
    path.write_bytes(b"int a;\n")
    panel = _panel(tmp_path)
    panel.resize(600, 400)
    panel.show()
    assert panel.open_path(path)
    cursor = panel.editor.textCursor()
    cursor.setPosition(0)
    cursor.insertText("/* new */\n")
    QTest.qWait(400)

    def colours(line: int) -> list[tuple[int, int]]:
        block = panel.editor.document().findBlockByNumber(line)
        return [(r.start, r.length) for r in block.layout().formats()]

    assert (0, len("/* new */")) in colours(0)
    assert (0, len("int")) in colours(1)
    assert panel.editor.viewportMargins().left() > 0  # the line numbers
    panel.close()


def test_a_file_changed_on_disk_is_not_overwritten_without_a_yes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "test_a.c"
    path.write_bytes(b"int a;\n")
    panel = _panel(tmp_path)
    panel.open_path(path)
    _type_at_end(panel, "mine")
    path.write_bytes(b"theirs\n")

    asked = _answer(monkeypatch, _Buttons.Cancel)
    assert not panel.save()
    assert asked and path.read_bytes() == b"theirs\n" and panel.dirty

    _answer(monkeypatch, _Buttons.Save)
    assert panel.save()
    assert path.read_bytes() == b"int a;\nmine"


def test_unsaved_edits_are_asked_about_and_discard_reads_the_file_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "test_a.c"
    path.write_bytes(b"int a;\n")
    panel = _panel(tmp_path)
    panel.open_path(path)
    _type_at_end(panel, "x")

    _answer(monkeypatch, _Buttons.Cancel)
    assert not panel.confirm_leave()
    panel.new()
    assert panel.editor.text() == "int a;\nx"

    _answer(monkeypatch, _Buttons.Discard)
    assert panel.confirm_leave()
    assert panel.open_path(path)
    assert panel.editor.text() == "int a;\n" and not panel.dirty


def test_a_new_file_is_saved_under_a_chosen_name_and_replaces_another_only_on_a_yes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    other = tmp_path / "old.c"
    other.write_bytes(b"old\r\n")
    target = tmp_path / "new.c"
    panel = _panel(tmp_path)
    panel.new()
    _type_at_end(panel, "int a;\n")
    chosen = [other]
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_a, **_k: (str(chosen[0]), ""))

    _answer(monkeypatch, _Buttons.Cancel)
    assert not panel.save() and other.read_bytes() == b"old\r\n"

    chosen[0] = target
    assert panel.save()
    assert target.read_bytes() == b"int a;\n" and not panel.dirty

    chosen[0] = other
    _answer(monkeypatch, _Buttons.Save)
    assert panel.save_as()
    assert other.read_bytes() == b"int a;\r\n"  # the replaced file keeps its own line endings


@pytest.mark.parametrize("data", [b"a\r\nb\n", "a\u2029b\n".encode()], ids=["mixed", "paragraph-separator"])
def test_a_file_the_editor_would_change_is_shown_read_only(tmp_path: Path, data: bytes) -> None:
    path = tmp_path / "odd.c"
    path.write_bytes(data)
    panel = _panel(tmp_path)

    assert panel.open_path(path)
    assert panel.editor.isReadOnly() and not panel.save_button.isEnabled()
    assert not panel.save_as_button.isEnabled() and panel.message.text()


def test_a_unit_under_test_is_shown_read_only(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / "unit.c"
    path.write_bytes(b"int a;\n")
    panel = _panel(tmp_path, ("unit.c",))

    assert panel.open_path(path)
    assert panel.editor.isReadOnly() and not panel.save_as_button.isEnabled()

    panel.new()
    _type_at_end(panel, "x")
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_a, **_k: (str(path), ""))
    _answer(monkeypatch, _Buttons.Save)
    assert not panel.save() and path.read_bytes() == b"int a;\n"


@pytest.mark.parametrize("data", [b"\x00\x01", None], ids=["binary", "missing"])
def test_what_cannot_be_opened_is_said_and_the_open_file_stays(tmp_path: Path, data: bytes | None) -> None:
    good = tmp_path / "test_a.c"
    good.write_bytes(b"int a;\n")
    bad = tmp_path / "bad.c"
    if data is not None:
        bad.write_bytes(data)
    panel = _panel(tmp_path)
    panel.open_path(good)

    assert not panel.open_path(bad)
    assert panel.editor.text() == "int a;\n" and "bad.c" in panel.message.text()


def test_a_character_the_file_cannot_hold_is_refused_and_kept(tmp_path: Path) -> None:
    path = tmp_path / "test_a.c"
    path.write_bytes(b"/* caf\xe9 */\n")
    panel = _panel(tmp_path)
    panel.open_path(path)
    _type_at_end(panel, "\u20ac")

    assert not panel.save()
    assert path.read_bytes() == b"/* caf\xe9 */\n" and panel.dirty and panel.message.text()


def test_escape_leaves_the_editor(tmp_path: Path) -> None:
    panel = _panel(tmp_path)
    panel.show()
    panel.activateWindow()
    assert QTest.qWaitForWindowActive(panel)
    panel.editor.setFocus()
    assert panel.editor.hasFocus()

    QTest.keyClick(panel.editor, Qt.Key.Key_Escape)

    assert not panel.editor.hasFocus()
    panel.close()


def test_the_window_asks_before_closing_over_unsaved_source(
    app_instance: QApplication, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    window = MainWindow()
    path = tmp_path / "test_a.c"
    path.write_bytes(b"int a;\n")
    assert window.c_editor.open_path(path)
    _type_at_end(window.c_editor, "x")
    window.show()

    _answer(monkeypatch, _Buttons.Cancel)
    assert not window.close()

    _answer(monkeypatch, _Buttons.Discard)
    assert window.close()
    assert window.tabs.indexOf(window.c_editor) == window.tabs.indexOf(window.editor) + 1


@pytest.mark.skipif(shutil.which("gcc") is None, reason="needs gcc on PATH")
def test_a_hand_written_test_is_edited_at_its_line_and_the_edit_is_what_runs(
    app_instance: QApplication, tmp_path: Path
) -> None:
    """The whole chain with the real engine and compiler: a test written by hand, run, edited from the tree."""
    window = MainWindow()
    root = _project(tmp_path)
    window.tree.analysis.setText(str(tmp_path / "ana" / "analysis.json"))
    assert window.project.open_project(str(root))
    _run(app_instance, window)
    (harness,) = (root / "build" / "ectt" / "host" / "generated").glob("*/calc/harness.c")
    marker = b"/* ectt:user-region: test-cases begin */"
    hand = b'\nvoid ectt_test_by_hand(void) { if (calc(9) != 10) { ectt_fail("a", "10", "x", "h.c", 1u); } }'
    harness.write_bytes(harness.read_bytes().replace(marker, marker + hand))
    assert _run(app_instance, window) == "pass"

    _select(window, "by_hand")
    assert window.tree.edit_button.isEnabled()
    window.tree.request_edit()

    editor = window.c_editor.editor
    assert window.tabs.currentWidget() is window.c_editor
    assert Path(editor.path) == harness and window.c_editor.message.text()
    assert "ectt_test_by_hand" in editor.textCursor().block().text()
    cursor = editor.document().find("!= 10")
    assert not cursor.isNull()
    cursor.insertText("!= 11")
    assert window.c_editor.save() and window.tree.wait_loaded()

    assert _run(app_instance, window) == "fail"  # regenerated, the edit kept, and it is what ran
    window.close()


def _project(tmp_path: Path) -> Path:
    root = analyzed(tmp_path, "int calc(int a) { return a + 1; }\n", "")
    project = Project.create(root, name="Demo")
    create_environment(project, Environment("host", "gcc", "host", ENVIRONMENT_FRAMEWORKS[0], sources=(UNIT,)))
    case = DataDrivenTestCase(
        case_id="c.1", unit=UNIT, function="calc",
        inputs=TestCaseInputs(parameters={"a": "1"}), expected=TestCaseExpected(return_value="2"), stubs=(),
    )
    (root / "tests").mkdir()
    save_test_cases_file(TestCasesFile("1", (refresh_digest(case),)), root / "tests" / "calc.tests")
    return root


def _run(app: QApplication, window: MainWindow) -> str:
    """Run everything from the tree; the outcome of the hand-written test, "" while there is none."""
    panel = window.tree
    assert panel.load()
    panel.run_all()
    deadline = time.monotonic() + 120
    while time.monotonic() < deadline and panel.running:
        app.processEvents()
        time.sleep(0.02)
    assert not panel.running and panel.wait_loaded()
    assert panel.tree is not None
    return next((n.outcome for n in panel.tree.node.walk() if n.name == "by_hand"), "")


def _select(window: MainWindow, name: str) -> None:
    model = window.tree.model

    def find(index: QModelIndex) -> QModelIndex | None:
        for row in range(model.rowCount(index)):
            child = model.index(row, 0, index)
            if str(child.data()).startswith(name):
                return child
            found = find(child)
            if found is not None:
                return found
        return None

    index = find(QModelIndex())
    assert index is not None, name
    window.tree.view.setCurrentIndex(index)


def test_a_unit_that_is_gone_does_not_unprotect_the_others(tmp_path: Path) -> None:
    path = tmp_path / "unit.c"
    path.write_bytes(b"int a;\n")
    panel = _panel(tmp_path, ("gone.c", "unit.c"))

    assert panel.open_path(path)
    assert panel.editor.isReadOnly()


def test_a_file_that_turns_out_to_be_a_unit_is_not_saved(tmp_path: Path) -> None:
    """The tree may finish loading after the file was opened."""
    path = tmp_path / "unit.c"
    path.write_bytes(b"int a;\n")
    units: list[str] = []
    panel = CEditorPanel(lambda: str(tmp_path), lambda: units)
    assert panel.open_path(path)
    _type_at_end(panel, "x")
    units.append("unit.c")

    assert not panel.save()
    assert path.read_bytes() == b"int a;\n" and panel.dirty and panel.message.text()


def test_shift_enter_and_a_pasted_line_separator_save_as_line_endings(tmp_path: Path) -> None:
    path = tmp_path / "test_a.c"
    path.write_bytes(b"int a;\r\n")
    panel = _panel(tmp_path)
    assert panel.open_path(path)
    panel.editor.moveCursor(panel.editor.textCursor().MoveOperation.End)
    QTest.keyClick(panel.editor, Qt.Key.Key_Return, Qt.KeyboardModifier.ShiftModifier)
    assert panel.editor.document().blockCount() == 3  # a real line, so it is numbered
    _type_at_end(panel, "int b;\u2028int c;")

    assert panel.save()

    assert path.read_bytes() == b"int a;\r\n\r\nint b;\r\nint c;"


def test_save_as_onto_its_own_file_still_asks_about_another_writer(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "test_a.c"
    path.write_bytes(b"int a;\n")
    panel = _panel(tmp_path)
    assert panel.open_path(path)
    _type_at_end(panel, "x")
    path.write_bytes(b"theirs\n")
    asked = _answer(monkeypatch, _Buttons.Cancel)
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_a, **_k: (str(path), ""))

    assert not panel.save_as()

    assert path.read_bytes() == b"theirs\n"
    assert len(asked) == 1


def test_a_file_written_by_the_save_asked_on_open_is_shown_as_written(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "test_a.c"
    path.write_bytes(b"old\n")
    panel = _panel(tmp_path)
    _type_at_end(panel, "new text\n")
    _answer(monkeypatch, _Buttons.Save)
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_a, **_k: (str(path), ""))

    assert panel.open_path(path)  # the unsaved new file is saved over the one being opened

    assert panel.editor.text() == path.read_text() == "new text\n"

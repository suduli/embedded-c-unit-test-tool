"""The stub configuration view. verifies: TOOL-UIX-180, TOOL-UIX-010. Real engine, libclang and gcc."""

from __future__ import annotations

import json
import shutil
import time
from pathlib import Path

import pytest

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication

from ectt.gui.rangedialog import RangeDialog
from ectt.gui.stubview import StubDialog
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
    load_test_cases_file,
    refresh_digest,
    save_test_cases_file,
)
from tests.cli.stub_project import cli

pytestmark = pytest.mark.skipif(shutil.which("gcc") is None, reason="needs gcc on PATH")

UNIT, OTHER = "src/calc.c", "src/other.c"
HEADER = (
    "#ifndef DEP_H\n#define DEP_H\nint get_value(int key);\nvoid fill(int *out);\nvoid log_it(int level);\n#endif\n"
)
CODE = '#include "dep.h"\nint calc(int a) { int x = 0; fill(&x); return get_value(a) + get_value(a) + x; }\n'
OTHER_CODE = '#include "dep.h"\nint other(int a) { log_it(a); return a; }\n'


def _case(case_id: str, returns: str = "13") -> DataDrivenTestCase:
    return refresh_digest(
        DataDrivenTestCase(
            case_id, UNIT, "calc", TestCaseInputs(parameters={"a": "1"}), TestCaseExpected(return_value=returns), ()
        )
    )


@pytest.fixture
def root(tmp_path: Path) -> Path:
    root = tmp_path / "proj with space ü"
    (root / "src").mkdir(parents=True)
    (root / UNIT).write_text(CODE, encoding="utf-8")
    (root / OTHER).write_text(OTHER_CODE, encoding="utf-8")
    (root / "src" / "dep.h").write_text(HEADER, encoding="utf-8")
    compdb = [{"directory": str(root), "file": f, "arguments": ["gcc", "-I.", "-c", f]} for f in (UNIT, OTHER)]
    (tmp_path / "compile_commands.json").write_text(json.dumps(compdb), encoding="utf-8")
    code, _out, err = cli(
        "analyze", "--compdb", str(tmp_path / "compile_commands.json"), "--root", str(root),
        "--output", str(tmp_path / "ana"), "--system-headers-from", "gcc",
    )
    assert code == 0, err
    project = Project.create(root, name="Demo")
    create_environment(
        project, Environment("host", "gcc", "host", ENVIRONMENT_FRAMEWORKS[0], sources=(UNIT, OTHER))
    )
    (root / "tests").mkdir()
    save_test_cases_file(TestCasesFile("1", (_case("c.1"), _case("c.2"))), root / "tests" / "calc.tests")
    return root


def _window(app: QApplication, root: Path) -> MainWindow:
    window = MainWindow()
    window.tree.confirm_stubs = lambda _units: True
    window.tree.analysis.setText(str(root.parent / "ana" / "analysis.json"))
    assert window.project.open_project(str(root)) and window.tree.load()
    return window


def _open(window: MainWindow, case_id: str = "c.1") -> None:
    assert window.tree.tree is not None
    assert window.editor.open_function(window.tree.tree, UNIT, "calc", "tests/calc.tests", case_id)


def _configure(
    window: MainWindow,
    monkeypatch: pytest.MonkeyPatch,
    settings: dict[str, dict[str, object]],
    order: str | None = None,
) -> None:
    """Set the named dependencies through the dialog's own widgets, then press its OK."""

    def fill(dialog: StubDialog) -> int:
        for name, setting in settings.items():
            dialog.select(name)
            dialog.mode.setCurrentIndex(dialog.mode.findData(setting.get("mode", "")))
            dialog.returns.setPlainText(str(setting.get("returns", "")))
            dialog.expect.setText(str(setting.get("expect", "")))
            for out, value in dict(setting.get("outs", {})).items():  # type: ignore[call-overload]
                dialog.outs[out].setText(value)
            for param, lines in dict(setting.get("args", {})).items():  # type: ignore[call-overload]
                dialog.args[param].setPlainText(lines)
        if order is not None:
            dialog.order.setPlainText(order)
        dialog.accept()
        return dialog.result()

    monkeypatch.setattr(StubDialog, "exec", fill)
    assert window.editor.stubs_button.isEnabled()
    window.editor.stubs_button.click()


def _run(app: QApplication, window: MainWindow) -> dict[str, int]:
    panel = window.tree
    assert panel.load()
    panel.view.setCurrentIndex(panel.model.index(0, 0))
    panel.run_all()
    deadline = time.monotonic() + 180
    while time.monotonic() < deadline and (panel.running or panel.loading):
        app.processEvents()
        time.sleep(0.02)
    assert not panel.running and panel.wait_loaded() and panel.tree is not None
    return dict(panel.tree.node.counts)


def _failures(window: MainWindow) -> list[tuple[str, str, str]]:
    assert window.tree.tree is not None
    return [
        (f["assertion"], f["expected"], f["actual"])
        for node in window.tree.tree.node.walk()
        for f in node.failures
    ]


def _stored(root: Path) -> dict[str, DataDrivenTestCase]:
    return {c.case_id: c for c in load_test_cases_file(root / "tests" / "calc.tests").cases}


def test_every_dependency_of_the_environment_is_listed_and_only_this_units_can_be_set(
    app_instance: QApplication, root: Path
) -> None:
    window = _window(app_instance, root)
    _open(window)

    dialog = window.editor.stub_dialog()

    assert dialog is not None
    assert [dialog.table.item(r, 0).text() for r in range(dialog.table.rowCount())] == ["fill", "get_value", "log_it"]
    dialog.select("log_it")
    assert not dialog.mode.isEnabled() and OTHER in dialog.note.text()
    dialog.select("fill")  # void: nothing to return, one output
    assert dialog.mode.isEnabled() and dialog.mode.findData("fixed") < 0 and list(dialog.outs) == ["out"]
    dialog.select("get_value")
    assert dialog.mode.findData("sequence") >= 0 and not dialog.outs


def test_stubs_set_in_the_view_are_saved_run_and_fail_when_the_expectation_is_wrong(
    app_instance: QApplication, root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    window = _window(app_instance, root)
    _open(window)
    before = _stored(root)["c.2"]

    _configure(window, monkeypatch, {
        "get_value": {"mode": "sequence", "returns": "1\n2", "expect": "2"},
        "fill": {"mode": "default", "outs": {"out": "10"}},
    })
    assert window.editor.save(), window.editor.message.text()

    saved = _stored(root)
    assert [(s.name, s.mode, s.returns, s.expect_calls, dict(s.out_parameters)) for s in saved["c.1"].stubs] == [
        ("fill", "default", (), None, {"out": "10"}),
        ("get_value", "sequence", ("1", "2"), "2", {}),
    ]
    assert not saved["c.1"].stale
    assert (saved["c.2"].stubs, saved["c.2"].recorded_digest) == ((), before.recorded_digest)

    # c.1 sees 1 + 2 + 10; c.2 programs nothing, so its stubs return 0.
    counts = _run(app_instance, window)
    assert (counts.get("pass"), counts.get("fail")) == (1, 1), window.tree.console.toPlainText()
    assert [f[1:] for f in _failures(window)] == [("13", "0")]

    _open(window)
    _configure(window, monkeypatch, {"get_value": {"mode": "sequence", "returns": "1\n2", "expect": "3"}})
    assert window.editor.save(), window.editor.message.text()
    counts = _run(app_instance, window)
    assert not counts.get("pass"), window.tree.console.toPlainText()
    assert ("get_value_expect_calls", "3", "2") in _failures(window)


def test_argument_checks_and_call_order_set_in_the_view_are_saved_run_and_fail(
    app_instance: QApplication, root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    window = _window(app_instance, root)
    _open(window)
    dialog = window.editor.stub_dialog()
    assert dialog is not None
    dialog.select("get_value")
    assert list(dialog.args) == ["key"]
    dialog.select("fill")  # a pointer cannot be compared by value, so none is offered
    assert not dialog.args
    before = _stored(root)["c.2"]
    settings: dict[str, dict[str, object]] = {
        "get_value": {"mode": "fixed", "returns": "6", "args": {"key": "\n1"}},
        "fill": {"mode": "default", "outs": {"out": "1"}},
    }

    _configure(window, monkeypatch, settings, order="fill\nget_value\n\nget_value\n")
    assert window.editor.save(), window.editor.message.text()

    saved = _stored(root)
    assert saved["c.1"].expected.call_order == ("fill", "get_value", "get_value")
    assert [dict(s.expect_args) for s in saved["c.1"].stubs] == [{}, {"key": ("", "1")}]
    assert saved["c.2"].recorded_digest == before.recorded_digest
    _open(window)
    dialog = window.editor.stub_dialog()
    assert dialog is not None
    dialog.select("get_value")
    assert dialog.args["key"].toPlainText() == "\n1"
    assert dialog.order.toPlainText() == "fill\nget_value\nget_value"
    # A change of another setting keeps both, and so does a copy.
    _configure(window, monkeypatch, {"fill": {"mode": "default", "outs": {"out": "1"}}})
    window.editor.copy()
    assert window.editor.save(), window.editor.message.text()
    stored = _stored(root)
    (copied,) = set(stored) - {"c.1", "c.2"}
    for case_id in ("c.1", copied):
        assert stored[case_id].expected.call_order == ("fill", "get_value", "get_value"), case_id
        assert dict(stored[case_id].stubs[1].expect_args) == {"key": ("", "1")}, case_id

    counts = _run(app_instance, window)
    assert (counts.get("pass"), counts.get("fail")) == (2, 1), window.tree.console.toPlainText()

    _open(window)
    wrong = {"get_value": {**settings["get_value"], "args": {"key": "2"}}}
    _configure(window, monkeypatch, wrong, order="get_value\nfill\nget_value")
    assert window.editor.save(), window.editor.message.text()
    _run(app_instance, window)
    failures = _failures(window)
    assert ("get_value_call1_key", "2", "1") in failures
    assert ("stub_call_order", "get_value,fill,get_value", "other-order") in failures


def test_an_order_alone_still_runs_and_a_name_that_is_no_dependency_is_not_taken(
    app_instance: QApplication, root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    window = _window(app_instance, root)
    _open(window)

    def fill(dialog: StubDialog) -> int:
        dialog.order.setPlainText("fill\nlog_it")  # log_it is the other unit's
        dialog.accept()
        assert dialog.result() != StubDialog.DialogCode.Accepted and "log_it" in dialog.note.text()
        dialog.order.setPlainText("fill\nget_value\nget_value")
        dialog.accept()
        return dialog.result()

    monkeypatch.setattr(StubDialog, "exec", fill)
    window.editor.stubs_button.click()
    assert window.editor.save(), window.editor.message.text()

    stored = _stored(root)["c.1"]
    assert (stored.stubs, stored.expected.call_order) == ((), ("fill", "get_value", "get_value"))
    _expect_return(root, "c.1", "0")
    _expect_return(root, "c.2", "0")
    assert _run(app_instance, window).get("pass") == 2, window.tree.console.toPlainText()
    _open(window)
    _configure(window, monkeypatch, {}, order="")
    assert window.editor.save() and _stored(root)["c.1"].expected.call_order == ()


def test_a_return_value_is_not_offered_for_a_struct(app_instance: QApplication, root: Path) -> None:
    window = _window(app_instance, root)
    _open(window)
    session = window.editor.session
    assert session is not None and session.dependencies is not None
    (entry,) = (d for d in session.dependencies if d["name"] == "get_value")
    entry["return_why_not"] = "returns a struct"  # as the engine says it; see the form test

    dialog = window.editor.stub_dialog()

    assert dialog is not None
    dialog.select("get_value")
    assert dialog.mode.findData("default") >= 0 and dialog.mode.findData("fixed") < 0
    assert dialog.mode.findData("sequence") < 0 and "returns a struct" in dialog.note.text()


def test_copies_and_ranges_keep_their_stubs_and_removing_the_last_one_still_runs(
    app_instance: QApplication, root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    window = _window(app_instance, root)
    _open(window)
    _configure(window, monkeypatch, {"get_value": {"mode": "fixed", "returns": "4", "expect": "2"}})
    window.editor.copy()  # an unsaved edit travels with the copy
    session = window.editor.session
    assert session is not None
    copied = window.editor._current_id()
    assert session.stub_spec(copied, "get_value") == {"mode": "fixed", "returns": ["4"], "expect_calls": "2"}
    assert window.editor.save(), window.editor.message.text()
    stored = _stored(root)
    assert stored[copied].stubs == stored["c.1"].stubs != ()

    def one_value(dialog: RangeDialog) -> int:
        dialog.table.item(0, 1).setText("5")
        dialog.table.item(0, 2).setText("5")
        dialog.accept()
        return dialog.result()

    monkeypatch.setattr(RangeDialog, "exec", one_value)
    _open(window)
    window.editor.ranges_button.click()
    (ranged,) = set(window.editor.session.rows()) - set(stored)
    assert window.editor.save(), window.editor.message.text()
    session = window.editor.session
    assert _stored(root)[ranged].stubs == stored["c.1"].stubs
    session.remove(ranged)
    session.remove(copied)
    assert window.editor.save()

    # fixed 4 twice, fill untouched: 8. Then the last stub goes and the stubs are plain again: 0.
    _expect_return(root, "c.1", "8")
    _expect_return(root, "c.2", "0")
    assert _run(app_instance, window).get("pass") == 2, window.tree.console.toPlainText()
    _open(window)
    _configure(window, monkeypatch, {"get_value": {"mode": ""}})
    assert window.editor.save() and _stored(root)["c.1"].stubs == ()
    _expect_return(root, "c.1", "0")
    assert _run(app_instance, window).get("pass") == 2, window.tree.console.toPlainText()


def _expect_return(root: Path, case_id: str, value: str) -> None:
    path = root / "tests" / "calc.tests"
    code, out, err = cli("test-case-show", "--root", str(root), "--file", "tests/calc.tests")
    assert code == 0, err
    edit = {"id": case_id, "unit": UNIT, "function": "calc", "return": value}
    code, _out, err = cli(
        "test-case-save", "--root", str(root), "--file", "tests/calc.tests",
        "--digest", json.loads(out)["digest"], "--edits", json.dumps([edit]),
    )
    assert code == 0, (err, path)


@pytest.mark.parametrize(
    "spec, why",
    [
        ({"mode": "fixed", "returns": ["1", "2"]}, "one return value"),
        ({"mode": "sequence"}, "at least one"),
        ({"mode": "fixed", "returns": ["1); abort(("]}, "not a plain C value"),
        ({"mode": "fixed", "returns": ["1"], "expect_calls": "-1"}, "non-negative"),
        ({"mode": "nonsense"}, "unknown mode"),
        ({"mode": "default", "out_parameters": {"a b": "1"}}, "not a C identifier"),
        ({"mode": "callback", "returns": ["f()"]}, "callback"),
        ({"mode": "callback", "returns": ["größe"]}, "callback"),  # a Python identifier, not a C one here
        ({"mode": "default", "out_parameters": {"wért": "1"}}, "not a C identifier"),
        ({"mode": "default", "out_parameters": {"out\n": "1"}}, "not a C identifier"),
        ({"mode": "default", "argument_checks": {}}, "unknown key"),
        ({"mode": "default", "expect_args": {"key": []}}, "at least one value"),
        ({"mode": "default", "expect_args": {"a b": ["1"]}}, "not a C identifier"),
        ({"mode": "default", "expect_args": {"key": ["", "1); abort(("]}}, "not a plain C value"),
        ({"mode": "default", "expect_args": {"key": ['"x"']}}, "quote or backslash"),
    ],
)
def test_a_badly_formed_stub_setting_is_not_written(
    root: Path, spec: dict[str, object], why: str
) -> None:
    path = root / "tests" / "calc.tests"
    before = path.read_bytes()
    code, out, _err = cli("test-case-show", "--root", str(root), "--file", "tests/calc.tests")
    edit = {"id": "c.1", "unit": UNIT, "function": "calc", "stubs": {"get_value": spec}}

    code, _out, err = cli(
        "test-case-save", "--root", str(root), "--file", "tests/calc.tests",
        "--digest", json.loads(out)["digest"], "--edits", json.dumps([edit]),
    )

    assert code != 0 and why in err, err
    assert path.read_bytes() == before


@pytest.mark.parametrize("order, why", [(["a b"], "C identifier"), ("fill", "list"), ([1], "list")])
def test_a_badly_formed_call_order_is_not_written(root: Path, order: object, why: str) -> None:
    path = root / "tests" / "calc.tests"
    before = path.read_bytes()
    code, out, _err = cli("test-case-show", "--root", str(root), "--file", "tests/calc.tests")
    edit = {"id": "c.1", "unit": UNIT, "function": "calc", "call_order": order}

    code, _out, err = cli(
        "test-case-save", "--root", str(root), "--file", "tests/calc.tests",
        "--digest", json.loads(out)["digest"], "--edits", json.dumps([edit]),
    )

    assert code != 0 and why in err, err
    assert path.read_bytes() == before


def test_the_form_names_each_dependency_and_why_one_cannot_be_programmed(tmp_path: Path) -> None:
    root = tmp_path / "p"
    (root / "src").mkdir(parents=True)
    (root / "src" / "dep.h").write_text(
        "int get_value(int key);\nvoid fill(int *out);\nvoid on_event(void (*cb)(void));\n"
        "struct pt { int x; };\nstruct pt get_point(struct pt from, float scale, const char *name, unsigned char id);\n",
        encoding="utf-8",
    )
    (root / UNIT).write_text(
        '#include "dep.h"\nint calc(int a) { int x = 0; struct pt p = {0}; fill(&x); on_event(0);'
        ' return get_value(a) + get_point(p, 1.0f, "n", 1).x + x; }\n',
        encoding="utf-8",
    )
    compdb = root / "compile_commands.json"
    compdb.write_text(
        json.dumps([{"directory": str(root), "file": UNIT, "arguments": ["gcc", "-I.", "-c", UNIT]}]),
        encoding="utf-8",
    )
    code, _out, err = cli("analyze", "--compdb", str(compdb), "--root", str(root), "--output", str(tmp_path / "o"))
    assert code == 0, err

    code, out, err = cli(
        "test-case-form", "--analysis", str(tmp_path / "o" / "analysis.json"), "--unit", UNIT, "--function", "calc"
    )

    assert code == 0, err
    stubs = {s["name"]: s for s in json.loads(out)["stubs"]}
    assert (stubs["fill"]["return"], stubs["fill"]["outs"], stubs["fill"]["why_not"]) == ("", ["out"], "")
    assert (stubs["get_value"]["return"], stubs["get_value"]["outs"]) == ("int", [])
    assert stubs["on_event"]["why_not"]
    assert (stubs["get_value"]["args"], stubs["get_value"]["return_why_not"]) == (["key"], "")
    # Only what compares by value is offered, and no value is offered for a struct result.
    assert stubs["get_point"]["args"] == ["id"]
    assert "struct or union" in stubs["get_point"]["return_why_not"]

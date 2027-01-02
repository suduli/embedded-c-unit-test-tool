"""test-case-form, test-case-show and test-case-save through the command line entry point."""

from __future__ import annotations

import io
import json
import shutil
from dataclasses import replace
from pathlib import Path

import pytest

from ectt.ana.frontend import parse
from ectt.ana.interface import extract_interfaces
from ectt.ana.persist import assemble_analysis_model, write_analysis_model
from ectt.cli import test_case_commands
from ectt.cli.dispatch import run
from ectt.cli.exit_codes import EXIT_SUCCESS
from ectt.core.determinism import FixedClock
from ectt.core.fs import OutputRoot
from ectt.prj.project import Project
from ectt.tcm.datacases import (
    DataDrivenTestCase,
    StubSpec,
    TestCaseExpected,
    TestCaseInputs,
    TestCasesFile,
    load_test_cases_file,
    refresh_digest,
    save_test_cases_file,
)
from tests.rep.test_tree import UNIT, _case, _project

FILE = "tests/calc.tests"


def _ectt(*argv: str) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    code = run(list(argv), stdout=out, stderr=err)
    return code, out.getvalue(), err.getvalue()


def show(root: Path, *more: str) -> dict:
    code, out, err = _ectt("test-case-show", "--root", str(root), *(more or ("--file", FILE)))
    assert code == EXIT_SUCCESS, err
    return json.loads(out)


def save(root: Path, edits: list, digest: str, *more: str, file: str = FILE) -> tuple[int, str, str]:
    return _ectt(
        "test-case-save", "--root", str(root), "--file", file, "--edits", json.dumps(edits), "--digest", digest, *more
    )


def one(**kw: object) -> dict:
    return {"id": "c.1", "unit": UNIT, "function": "add", **kw}


def test_show_then_save_then_show(tmp_path: Path) -> None:
    """verifies: TOOL-UIX-150, TOOL-UIX-010"""
    _project(tmp_path, [_case("c.1", "add")])
    before = show(tmp_path)
    assert before["cases"][0]["parameters"] == {"a": "1"} and before["comments"] == 0
    code, out, err = save(tmp_path, [one(parameters={"a": "-5"})], before["digest"])
    assert code == EXIT_SUCCESS, err
    assert json.loads(out) == show(tmp_path) and show(tmp_path)["cases"][0]["parameters"] == {"a": "-5"}


def test_a_file_changed_since_it_was_shown_is_not_overwritten(tmp_path: Path) -> None:
    """verifies: TOOL-UIX-150"""
    _project(tmp_path, [_case("c.1", "add")])
    digest = show(tmp_path)["digest"]
    save_test_cases_file(TestCasesFile(1, (_case("c.1", "add", a="8"),)), tmp_path / FILE)
    kept = (tmp_path / FILE).read_bytes()
    code, _, err = save(tmp_path, [one(parameters={"a": "2"})], digest)
    assert code != EXIT_SUCCESS and "changed" in err and (tmp_path / FILE).read_bytes() == kept


def test_comments_need_consent(tmp_path: Path) -> None:
    """verifies: TOOL-UIX-150"""
    _project(tmp_path, [_case("c.1", "add")])
    path = tmp_path / FILE
    path.write_text("# mine\n" + path.read_text(encoding="utf-8"), encoding="utf-8", newline="\n")
    seen = show(tmp_path)
    assert seen["comments"] == 1
    assert save(tmp_path, [one(parameters={"a": "2"})], seen["digest"])[0] != EXIT_SUCCESS
    assert "# mine" in path.read_text(encoding="utf-8")
    assert save(tmp_path, [one(parameters={"a": "2"})], seen["digest"], "--discard-comments")[0] == EXIT_SUCCESS


def test_the_first_save_creates_the_file(tmp_path: Path) -> None:
    """verifies: TOOL-UIX-150"""
    _project(tmp_path, [])
    (tmp_path / FILE).unlink()
    assert show(tmp_path) == {"cases": [], "comments": 0, "digest": "", "file": FILE}
    assert save(tmp_path, [one(parameters={"a": "1"}, **{"return": "1"})], "")[0] == EXIT_SUCCESS
    assert len(show(tmp_path)["cases"]) == 1


def test_the_units_own_file_is_picked_and_ids_used_elsewhere_are_listed(tmp_path: Path) -> None:
    """verifies: TOOL-UIX-150 - a second file for a unit would stop it being run from the tree."""
    _project(tmp_path, [_case("c.1", "add")])
    view = show(tmp_path, "--unit", UNIT)
    assert view["file"] == FILE and view["unit_files"] == [FILE] and view["taken_ids"] == []
    assert show(tmp_path, "--file", "tests/more.tests", "--unit", UNIT)["taken_ids"] == ["c.1"]
    fresh = show(tmp_path, "--unit", "src/other.c")
    assert fresh["file"].startswith("tests/src_other.c-") and fresh["digest"] == ""


@pytest.mark.parametrize("file", ["src/calc.c", "tests/calc.yaml", "../x.tests", "tests/../src/x.tests"])
def test_only_test_case_files_are_written(tmp_path: Path, file: str) -> None:
    """verifies: TOOL-UIX-150"""
    _project(tmp_path, [])
    assert save(tmp_path, [one()], "", file=file)[0] != EXIT_SUCCESS


def test_an_id_used_in_another_file_of_the_unit_is_refused(tmp_path: Path) -> None:
    """verifies: TOOL-UIX-150, TOOL-TCD-140"""
    _project(tmp_path, [_case("c.1", "add")])
    code, _, err = save(tmp_path, [one(parameters={"a": "1"})], "", file="tests/more.tests")
    assert code != EXIT_SUCCESS and "c.1" in err and not (tmp_path / "tests/more.tests").exists()


@pytest.mark.parametrize(
    "bad",
    [{"id": "c.1"}, one(oops="1"), one(parameters={"a": 1}), "text", one(globals={"g[": "1"}), one(**{"return": 1})],
)
def test_a_malformed_edit_leaves_the_file_alone(tmp_path: Path, bad: object) -> None:
    """verifies: TOOL-UIX-150"""
    _project(tmp_path, [_case("c.1", "add")])
    kept = (tmp_path / FILE).read_bytes()
    assert save(tmp_path, [bad], show(tmp_path)["digest"])[0] != EXIT_SUCCESS
    assert (tmp_path / FILE).read_bytes() == kept


def test_saving_one_case_leaves_the_others_as_they_were(tmp_path: Path) -> None:
    """verifies: TOOL-UIX-150"""
    rich = refresh_digest(
        DataDrivenTestCase(
            "c.2", UNIT, "add",
            TestCaseInputs({"a": "3"}, {"g_frame.header.len": "4"}),
            TestCaseExpected({"code": "0"}),
            (StubSpec("read", "return", ("7",)),),
            requirements=("REQ-1",), extra={"note": "keep"},
        )
    )
    _project(tmp_path, [_case("c.1", "add"), rich])
    before = load_test_cases_file(tmp_path / FILE).cases[1]
    assert save(tmp_path, [one(parameters={"a": "2"})], show(tmp_path)["digest"])[0] == EXIT_SUCCESS
    assert load_test_cases_file(tmp_path / FILE).cases[1] == before


SOURCE = b"""typedef struct { int len; } frame_t;
int g_sum; const int g_limit = 9; static int s_count; frame_t g_frame;
int add(int a, unsigned char b) { g_sum = a + b; s_count++; g_frame.len = 1; return g_sum > g_limit; }
void reset(void) { g_sum = 0; }
static int hidden(void) { return 1; }
"""


def _analysis(tmp_path: Path) -> Path:
    unit = extract_interfaces(parse("a.c", args=["-std=gnu89"], unsaved_files=[("a.c", SOURCE)]))
    model = assemble_analysis_model(
        [unit], clock=FixedClock("2026-11-18T00:00:00Z"), input_digests={"a.c": "0" * 64},
        tool_version="test", front_end="libclang",
    )
    return write_analysis_model(OutputRoot(tmp_path / "out", source_roots=[tmp_path / "src"]), "analysis.json", model)


def _form(tmp_path: Path, function: str, unit: str = "a.c") -> tuple[int, str, str]:
    return _ectt("test-case-form", "--analysis", str(_analysis(tmp_path)), "--unit", unit, "--function", function)


def test_the_form_lists_what_a_case_of_the_function_can_hold(tmp_path: Path) -> None:
    """verifies: TOOL-UIX-150"""
    code, out, err = _form(tmp_path, "add")
    assert code == EXIT_SUCCESS, err
    form = json.loads(out)
    assert [(p["name"], p["type"], p["usable"]) for p in form["parameters"]] == [("a", "int", True), ("b", "unsigned char", True)]
    assert form["return"] == "int" and form["return_comparable"]
    usable = {g["name"]: (g["input"], g["expected"]) for g in form["globals"]}
    assert usable == {"g_frame": (True, True), "g_limit": (False, True), "g_sum": (True, True), "s_count": (False, False)}
    assert all(bool(g["why_not"]) == (not (g["input"] and g["expected"])) for g in form["globals"])


def test_a_void_function_has_no_return_column(tmp_path: Path) -> None:
    """verifies: TOOL-UIX-150"""
    form = json.loads(_form(tmp_path, "reset")[1])
    assert form["return"] == "" and form["parameters"] == []


@pytest.mark.parametrize("function, unit, named", [("nope", "a.c", "nope"), ("add", "b.c", "b.c"), ("hidden", "a.c", "hidden")])
def test_the_form_refuses_by_name(tmp_path: Path, function: str, unit: str, named: str) -> None:
    """verifies: TOOL-UIX-150"""
    code, _, err = _form(tmp_path, function, unit)
    assert code != EXIT_SUCCESS and named in err


def test_a_case_without_a_digest_does_not_block_a_save(tmp_path: Path) -> None:
    """verifies: TOOL-UIX-150 - it is written back without one, and stays stale."""
    bare = replace(_case("c.2", "add"), recorded_digest=None)
    _project(tmp_path, [])
    path = tmp_path / FILE
    save_test_cases_file(TestCasesFile(1, (_case("c.1", "add"), bare)), path, keep_undigested=True)
    assert [c["stale"] for c in show(tmp_path)["cases"]] == [False, True]
    code, _, err = save(tmp_path, [one(parameters={"a": "2"})], show(tmp_path)["digest"])
    assert code == EXIT_SUCCESS, err
    assert load_test_cases_file(path).cases[1].recorded_digest is None


def test_an_unreadable_file_stops_a_second_file_and_new_ids(tmp_path: Path) -> None:
    """verifies: TOOL-UIX-150, TOOL-TCD-140"""
    _project(tmp_path, [])
    (tmp_path / "tests" / "broken.tests").write_text("oops: [", encoding="utf-8")
    code, _, err = _ectt("test-case-show", "--root", str(tmp_path), "--unit", UNIT)
    assert code != EXIT_SUCCESS and "broken.tests" in err
    code, _, err = save(tmp_path, [one(parameters={"a": "1"})], "", file="tests/more.tests")
    assert code != EXIT_SUCCESS and "broken.tests" in err


def test_a_value_that_would_be_read_back_differently_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """verifies: TOOL-UIX-150"""
    _project(tmp_path, [_case("c.1", "add")])
    kept = (tmp_path / FILE).read_bytes()
    digest = show(tmp_path)["digest"]
    # A writer that loses part of a value: what is tested is that such a file is never written.
    dump = test_case_commands.dump_test_cases_document
    monkeypatch.setattr(
        test_case_commands, "dump_test_cases_document", lambda *a, **k: dump(*a, **k).replace("xy", "x")
    )
    code, _, err = save(tmp_path, [one(parameters={"a": "xy"})], digest)
    assert code != EXIT_SUCCESS and (tmp_path / FILE).read_bytes() == kept, err


def test_the_form_marks_structs_and_floats(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """verifies: TOOL-UIX-150"""
    source = b"typedef struct { int x; } pt_t; float gf; float half(pt_t p, int n) { gf = n; return p.x; }\n"
    monkeypatch.setitem(globals(), "SOURCE", source)
    code, out, err = _form(tmp_path, "half")
    assert code == EXIT_SUCCESS, err
    form = json.loads(out)
    assert [(p["usable"], p["shape"]["kind"]) for p in form["parameters"]] == [(True, "struct"), (True, "int")]
    assert form["return_needs_tolerance"] and form["globals"][0]["needs_tolerance"]


def test_the_form_says_what_a_pointer_points_to_and_whether_it_is_an_output(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """verifies: TOOL-UIX-160, TOOL-TCD-040"""
    source = (
        b"typedef struct { int gain; } Cfg; struct hidden;\n"
        b"int fill(const Cfg *cfg, unsigned char *buf, int a[], int b[4], int len, void *v, struct hidden *h, char **s)"
        b" { return len; }\n"
    )
    monkeypatch.setitem(globals(), "SOURCE", source)
    code, out, err = _form(tmp_path, "fill")
    assert code == EXIT_SUCCESS, err
    given = {p["name"]: p for p in json.loads(out)["parameters"]}
    assert all(p["usable"] for p in given.values())
    assert {name: p["shape"]["kind"] for name, p in given.items()} == {
        "cfg": "pointer", "buf": "pointer", "a": "pointer", "b": "array", "len": "int",
        "v": "pointer", "h": "pointer", "s": "pointer",
    }
    assert {name: p["shape"]["element"]["kind"] for name, p in given.items() if "element" in p["shape"]} == {
        "cfg": "struct", "buf": "int", "a": "int", "b": "int",
    }
    assert [name for name, p in given.items() if p["output"]] == ["buf", "a", "b"]


def test_an_expected_output_is_saved_shown_copied_and_removed(tmp_path: Path) -> None:
    """verifies: TOOL-UIX-150, TOOL-TCD-040"""
    _project(tmp_path, [_case("c.1", "add"), _case("c.2", "add")])
    untouched = load_test_cases_file(tmp_path / FILE).cases[1]
    edits = [one(parameters={"buf": "[2]", "buf[0]": "1"}, expected_out_parameters={"buf[1]": "5", "out": "8"})]
    code, out, err = save(tmp_path, edits, show(tmp_path)["digest"])
    assert code == EXIT_SUCCESS, err
    shown = json.loads(out)
    assert shown["cases"][0]["expected_out_parameters"] == {"buf[1]": "5", "out": "8"}
    assert shown["cases"][0]["parameters"]["buf"] == "[2]" and not shown["cases"][0]["stale"]
    assert load_test_cases_file(tmp_path / FILE).cases[1] == untouched

    edits = [one(id="c.3", copy_of="c.1"), one(expected_out_parameters={"buf[1]": None})]
    code, out, err = save(tmp_path, edits, shown["digest"])
    assert code == EXIT_SUCCESS, err
    outputs = {c["id"]: c["expected_out_parameters"] for c in json.loads(out)["cases"]}
    assert outputs == {"c.1": {"out": "8"}, "c.2": {}, "c.3": {"buf[1]": "5", "out": "8"}}


@pytest.mark.parametrize("character", ["\x7f", "\x92", "\uffff"], ids=["delete", "c1-control", "noncharacter"])
def test_a_value_the_harness_would_refuse_for_a_control_character_is_not_saved(
    tmp_path: Path, character: str
) -> None:
    """verifies: TOOL-UIX-150"""
    _project(tmp_path, [_case("c.1", "add")])
    kept = (tmp_path / FILE).read_bytes()
    code, _, err = save(tmp_path, [one(parameters={"a": f"x{character}y"})], show(tmp_path)["digest"])
    assert code != EXIT_SUCCESS and (tmp_path / FILE).read_bytes() == kept, err


@pytest.mark.skipif(shutil.which("gcc") is None or shutil.which("gcov") is None, reason="needs gcc and gcov")
def test_a_character_yaml_reads_as_a_line_break_is_saved_and_reaches_the_function(tmp_path: Path) -> None:
    """verifies: TOOL-UIX-150"""
    root, unit = tmp_path / "my project é", "src/a.c"
    (root / "src").mkdir(parents=True)
    (root / unit).write_text(
        "int second(const char *s)\n{\n    return (unsigned char)s[1];\n}\n", encoding="utf-8", newline="\n"
    )
    Project.create(root, name="Demo", source_roots=["src"])
    edit = {"id": "c.1", "unit": unit, "function": "second", "parameters": {"s": '"a\x85b"'}, "return": "194"}
    code, _, err = save(root, [edit], "", file="tests/a.tests")
    assert code == EXIT_SUCCESS, err

    compdb = [{"directory": str(root), "file": unit, "arguments": ["gcc", "-c", unit]}]
    (tmp_path / "compile_commands.json").write_text(json.dumps(compdb), encoding="utf-8")
    cases, harness = str(root / "tests" / "a.tests"), tmp_path / "harness"
    for argv in (
        ("analyze", "--compdb", str(tmp_path / "compile_commands.json"), "--root", str(root),
         "--output", str(tmp_path / "ana"), "--system-headers-from", "gcc"),
        ("generate-harness", "--analysis", str(tmp_path / "ana" / "analysis.json"), "--unit", unit,
         "--output", str(harness), "--test-cases", cases),
    ):
        code, out, err = _ectt(*argv)
        assert code == EXIT_SUCCESS, err + out
    code, out, err = _ectt("build-run", "--root", str(root), "--unit", unit, "--harness", str(harness / "a"),
                           "--test-cases", cases, "--output", str(tmp_path / "results"))
    assert code == EXIT_SUCCESS and json.loads(out)["outcome"] == "pass", out + err

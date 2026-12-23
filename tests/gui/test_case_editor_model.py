"""The test case edit session against real projects, no Qt. verifies: TOOL-UIX-150."""

from __future__ import annotations

from pathlib import Path

import pytest

from ectt.gui.caseeditor import CaseEditSession, Column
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

RICH = refresh_digest(
    DataDrivenTestCase(
        "c.1", UNIT, "add",
        TestCaseInputs({"a": "1"}, {"g_frame.header.len": "4"}),
        TestCaseExpected({"code": "0"}),
        (StubSpec("read", "return", ("7",)),),
    )
)


def opened(tmp_path: Path, function: str = "add") -> CaseEditSession:
    return CaseEditSession.open(str(tmp_path), "", UNIT, function)


def column(session: CaseEditSession, section: str, name: str = "") -> Column:
    return next(c for c in session.columns if (c.section, c.name) == (section, name))


def project(tmp_path: Path, *cases: DataDrivenTestCase) -> CaseEditSession:
    _project(tmp_path, list(cases) or [_case("c.1", "add")])
    return opened(tmp_path)


def stored(tmp_path: Path) -> dict[str, DataDrivenTestCase]:
    return {c.case_id: c for c in load_test_cases_file(tmp_path / FILE).cases}


def test_edit_save_and_reopen(tmp_path: Path) -> None:
    session = project(tmp_path)
    assert session.file == FILE and session.rows() == ["c.1"]
    a = column(session, "parameters", "a")
    session.set_value("c.1", a, "7")
    assert session.dirty and session.save() == "" and not session.dirty
    assert opened(tmp_path).value("c.1", a) == "7"


def test_setting_a_value_back_is_not_a_change(tmp_path: Path) -> None:
    session = project(tmp_path)
    a = column(session, "parameters", "a")
    session.set_value("c.1", a, "7")
    session.set_value("c.1", a, "1")
    assert not session.dirty


def test_blank_means_not_given(tmp_path: Path) -> None:
    session = project(tmp_path)
    session.set_value("c.1", column(session, "return"), "  ")
    assert session.save() == ""
    assert stored(tmp_path)["c.1"].expected.return_value is None


def test_a_missing_parameter_is_reported_but_can_be_saved(tmp_path: Path) -> None:
    session = project(tmp_path)
    new = session.add()
    assert new == "add.1" and "a" in session.problems(new)[0] and session.save() == ""
    assert set(stored(tmp_path)) == {"c.1", "add.1"}


def test_a_refused_save_keeps_the_edits(tmp_path: Path) -> None:
    session = project(tmp_path)
    a = column(session, "parameters", "a")
    session.set_value("c.1", a, "7")
    save_test_cases_file(TestCasesFile(1, (_case("c.1", "add", a="8"),)), tmp_path / FILE)
    assert "changed" in session.save()
    assert session.dirty and session.value("c.1", a) == "7"


def test_a_unit_without_a_file_gets_one(tmp_path: Path) -> None:
    _project(tmp_path, [])
    (tmp_path / FILE).unlink()
    session = opened(tmp_path)
    assert session.file.startswith("tests/src_calc.c-") and session.rows() == []
    session.add()
    assert session.save() == ""
    assert len(load_test_cases_file(tmp_path / session.file).cases) == 1


def test_nested_values_are_shown_read_only_and_kept(tmp_path: Path) -> None:
    session = project(tmp_path, RICH)
    nested = column(session, "globals", "g_frame.header.len")
    returns = column(session, "return")
    assert not nested.editable and nested.why_not and not returns.editable
    assert session.value("c.1", nested) == "4" and session.value("c.1", returns) == '{"code": "0"}'
    session.set_value("c.1", nested, "5")
    assert not session.dirty
    session.set_value("c.1", column(session, "parameters", "a"), "9")
    assert session.save() == ""
    kept = stored(tmp_path)["c.1"]
    assert kept.inputs.global_inits == {"g_frame.header.len": "4"} and kept.expected == RICH.expected


def test_add_then_remove_leaves_nothing_to_save(tmp_path: Path) -> None:
    session = project(tmp_path)
    session.remove(session.add())
    assert not session.dirty and session.rows() == ["c.1"]


def test_an_id_removed_but_not_yet_saved_is_not_handed_out_again(tmp_path: Path) -> None:
    session = project(tmp_path, _case("add.1", "add"))
    session.remove("add.1")
    assert session.add() == "add.2" and session.save() == ""
    assert list(stored(tmp_path)) == ["add.2"]


def test_an_id_used_in_another_file_is_not_handed_out(tmp_path: Path) -> None:
    session = project(tmp_path)
    save_test_cases_file(TestCasesFile(1, (_case("add.4", "add"),)), tmp_path / "tests" / "more.tests")
    session = CaseEditSession.open(str(tmp_path), "", UNIT, "add", FILE)
    assert session.other_files == ["tests/more.tests"]
    assert session.add() == "add.5" and session.save() == ""


def test_a_copy_carries_the_stubs_and_pending_edits(tmp_path: Path) -> None:
    session = project(tmp_path, RICH)
    session.set_value("c.1", column(session, "parameters", "a"), "5")
    first = session.copy("c.1")
    second = session.copy(first)
    session.remove("c.1")
    assert session.save() == ""
    cases = stored(tmp_path)
    assert set(cases) == {first, second}
    assert all(c.stubs == RICH.stubs and c.inputs.parameters == {"a": "5"} for c in cases.values())


def test_columns_come_from_the_cases_without_an_analysis(tmp_path: Path) -> None:
    session = project(tmp_path)
    assert [(c.section, c.editable) for c in session.columns] == [("parameters", True), ("return", True)]
    assert session.error == "" and session.can_add


def test_a_bad_analysis_file_leaves_editing_but_not_adding(tmp_path: Path) -> None:
    _project(tmp_path, [_case("c.1", "add")])
    session = CaseEditSession.open(str(tmp_path), str(tmp_path / "gone.json"), UNIT, "add")
    assert session.loaded and session.error and not session.can_add and session.rows() == ["c.1"]


def test_an_unreadable_file_is_not_opened_for_editing(tmp_path: Path) -> None:
    _project(tmp_path, [])
    (tmp_path / FILE).write_text("nonsense: [", encoding="utf-8")
    session = CaseEditSession.open(str(tmp_path), "", UNIT, "add", FILE)
    assert not session.loaded and session.error and not session.can_add


def test_without_an_analysis_or_a_case_nothing_can_be_added(tmp_path: Path) -> None:
    _project(tmp_path, [])
    session = opened(tmp_path)
    assert session.loaded and not session.can_add and session.error


def test_a_copy_keeps_its_sources_spelling_of_the_unit(tmp_path: Path) -> None:
    session = project(tmp_path, _case("c.1", "add", unit=f"./{UNIT}"))
    new = session.copy("c.1")
    assert session.save() == "" and new in stored(tmp_path)


@pytest.mark.parametrize("comparison, editable", [({}, False), ({"return": {"absolute": "0.1"}}, True)])
def test_a_float_result_is_edited_only_where_it_has_a_tolerance(
    tmp_path: Path, comparison: dict[str, dict[str, str]], editable: bool
) -> None:
    case = refresh_digest(
        DataDrivenTestCase("c.1", UNIT, "add", TestCaseInputs({"a": "1"}), TestCaseExpected("1.5", comparison=comparison), ())
    )
    session = project(tmp_path, case)
    session._tolerance = {("return", "")}  # what the form says for a float return
    returns = column(session, "return")
    session.set_value("c.1", returns, "2.5")
    assert session.dirty == editable and bool(session.why_not("c.1", returns)) != editable


def test_without_an_analysis_a_tolerance_shows_that_a_new_case_needs_one(tmp_path: Path) -> None:
    case = refresh_digest(
        DataDrivenTestCase(
            "c.1", UNIT, "add", TestCaseInputs({"a": "1"}),
            TestCaseExpected("1.5", comparison={"return": {"absolute": "0.1"}}), (),
        )
    )
    session = project(tmp_path, case)
    returns = column(session, "return")
    new, copy = session.add(), session.copy("c.1")
    session.set_value(new, returns, "2.5")
    assert session.why_not(new, returns) and session.value(new, returns) == ""
    assert not session.why_not("c.1", returns) and not session.why_not(copy, returns)

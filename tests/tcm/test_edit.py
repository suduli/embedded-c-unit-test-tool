"""verifies: TOOL-UIX-150, TOOL-TCD-140"""

from __future__ import annotations

from dataclasses import replace

import pytest

from ectt.tcm.datacases import (
    DataDrivenTestCase,
    StubSpec,
    TestCaseExpected,
    TestCaseInputs,
    TestCaseOrigin,
    TestCasesFile,
    refresh_digest,
)
from ectt.tcm.edit import CaseEdit, apply_edits, next_case_id
from ectt.tcm.errors import DuplicateTestCaseError, InvalidTestCaseError

RICH = refresh_digest(
    DataDrivenTestCase(
        case_id="add.1",
        unit="src/calc.c",
        function="add",
        inputs=TestCaseInputs({"a": "1", "b": "2"}, {"g_frame.header.len": "4"}),
        expected=TestCaseExpected({"code": "0"}, {"g_sum": "3"}, {}, {"g_sum": {"absolute": "0.1"}}),
        stubs=(StubSpec("read", "return", ("7",)),),
        origin=TestCaseOrigin("atg", engine="bva", review_state="approved"),
        requirements=("REQ-1",),
        suites=("smoke",),
        extra={"note": "keep"},
    )
)
DOC = TestCasesFile(1, (RICH,), extra={"owner": "me"})


def edit(**kw: object) -> CaseEdit:
    return CaseEdit(**{"case_id": "add.1", "unit": "src/calc.c", "function": "add", **kw})  # type: ignore[arg-type]


def test_an_edit_changes_only_the_named_value() -> None:
    """verifies: TOOL-UIX-150 - stubs, requirements, origin and unknown fields survive."""
    out = apply_edits(DOC, [edit(parameters={"a": "9"})])
    case = out.cases[0]
    assert case.inputs.parameters == {"a": "9", "b": "2"}
    assert not case.stale and case.content_digest != RICH.content_digest
    assert replace(case, inputs=RICH.inputs, recorded_digest=None, content_digest="") == replace(
        RICH, recorded_digest=None, content_digest=""
    )
    assert out.extra == {"owner": "me"}


def test_none_removes_and_takes_its_tolerance_along() -> None:
    """verifies: TOOL-UIX-150"""
    case = apply_edits(DOC, [edit(global_finals={"g_sum": None})]).cases[0]
    assert case.expected.global_finals == {} and case.expected.comparison == {}
    assert case.inputs == RICH.inputs


def test_an_expected_output_is_set_removed_with_its_tolerance_and_copied() -> None:
    """verifies: TOOL-UIX-150, TOOL-TCD-040"""
    given = replace(
        RICH.expected, out_parameters={"out[0]": "1.5", "out[1]": "2"},
        comparison={"g_sum": {"absolute": "0.1"}, "out[0]": {"absolute": "0.1"}},
    )
    doc = replace(DOC, cases=(refresh_digest(replace(RICH, expected=given)),))
    changed, copy = apply_edits(
        doc,
        [edit(out_parameters={"out[0]": None, "out[1]": "3"}), edit(case_id="add.2", copy_of="add.1")],
    ).cases
    assert changed.expected.out_parameters == {"out[1]": "3"}
    assert changed.expected.comparison == {"g_sum": {"absolute": "0.1"}} and not changed.stale
    assert copy.expected == given
    assert apply_edits(doc, [edit(out_parameters={"out[1]": "2"})]) == doc


def test_an_edit_that_changes_nothing_keeps_the_case() -> None:
    """verifies: TOOL-UIX-150"""
    assert apply_edits(DOC, [edit(parameters={"a": "1"})]) == DOC


def test_an_untouched_stale_case_stays_stale() -> None:
    """verifies: TOOL-TCD-140"""
    stale = replace(RICH, case_id="add.2", recorded_digest="0" * 64)
    out = apply_edits(replace(DOC, cases=(RICH, stale)), [edit(parameters={"a": "9"})])
    assert out.cases[1] == stale and out.cases[1].stale


def test_a_new_case_and_a_copy() -> None:
    """verifies: TOOL-UIX-150"""
    out = apply_edits(
        DOC,
        [
            edit(case_id="add.2", parameters={"a": "5", "b": "6"}, return_value="11", set_return=True),
            edit(case_id="add.3", copy_of="add.1", parameters={"a": "0"}),
        ],
    )
    new, copy = out.cases[1:]
    assert new.expected.return_value == "11" and new.origin.author == "human" and not new.stale
    assert copy.stubs == RICH.stubs and copy.inputs.parameters == {"a": "0", "b": "2"}
    assert copy.origin == TestCaseOrigin() and copy.requirements == ("REQ-1",)


def test_a_case_can_be_copied_and_removed_in_one_save() -> None:
    """verifies: TOOL-UIX-150"""
    out = apply_edits(DOC, [edit(case_id="add.2", copy_of="add.1")], ("add.1",))
    assert [case.case_id for case in out.cases] == ["add.2"] and out.cases[0].stubs == RICH.stubs


@pytest.mark.parametrize(
    "edits, remove, error",
    [
        ([edit(function="sub")], (), InvalidTestCaseError),
        ([edit(case_id="x", copy_of="gone")], (), InvalidTestCaseError),
        ([edit()], ("add.1",), InvalidTestCaseError),
        ([], ("gone",), InvalidTestCaseError),
        ([edit(), edit()], (), DuplicateTestCaseError),
    ],
)
def test_refusals(edits: list[CaseEdit], remove: tuple[str, ...], error: type[Exception]) -> None:
    """verifies: TOOL-UIX-150"""
    with pytest.raises(error):
        apply_edits(DOC, edits, remove)


def test_next_case_id_does_not_fill_gaps() -> None:
    """verifies: TOOL-TCD-140"""
    assert next_case_id("add", []) == "add.1"
    assert next_case_id("add", ["add.1", "add.7", "add.x", "sub.9"]) == "add.8"


def test_new_ids_fit_the_generator() -> None:
    """verifies: TOOL-UIX-150 - at most 64 characters, and no two ids with one C name."""
    long = "Rte_Read_RPortVehicleSpeedInformation_DataElementVehicleSpeed_Value"
    first = next_case_id(long, [])
    assert len(first) <= 64 and next_case_id(long, [first]) != first
    assert next_case_id("isz", ["isz_1"]) == "isz.2"

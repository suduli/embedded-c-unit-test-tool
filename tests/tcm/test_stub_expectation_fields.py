# verifies: TOOL-TCD-030, TOOL-TCD-040, TOOL-TCD-140
"""``expect_args`` and ``call_order``: older content unchanged, and nothing drops them (issue #135)."""

from __future__ import annotations

import csv
import hashlib
import io

import pytest

from ectt.atg.lifecycle import make_candidate
from ectt.ext.parity import find_portability_issues
from ectt.mig.formats import _case as published_case
from ectt.mig.formats import _tests_file_example
from ectt.prj.yaml_adapter import RestrictedYamlAdapter
from ectt.tcm.datacases import (
    DataDrivenTestCase,
    StubSpec,
    TestCaseExpected,
    TestCaseInputs,
    TestCasesFile,
    dump_test_cases_document,
    parse_test_cases_document,
    refresh_digest,
)
from ectt.tcm.edit import CaseEdit, apply_edits
from ectt.tcm.errors import TcmError
from ectt.tcm.interchange import COLUMNS, export_cases, import_cases
from ectt.tcm.ranged import RangedInput, expand_case

ARGS = {"key": ("5", "", "7")}
ORDER = ("open_it", "hal_read", "open_it")


def _case(args: dict[str, tuple[str, ...]], order: tuple[str, ...]) -> DataDrivenTestCase:
    return refresh_digest(
        DataDrivenTestCase(
            "c.1", "src/a.c", "f", TestCaseInputs(parameters={"a": "1"}), TestCaseExpected("0", call_order=order),
            (StubSpec("hal_read", "fixed", ("1",), expect_args=args),),
        )
    )


FULL = _case(ARGS, ORDER)


def _parsed(text: str) -> TestCasesFile:
    return parse_test_cases_document(RestrictedYamlAdapter().load(text))


def test_a_file_without_the_new_keys_keeps_its_digest_and_its_bytes() -> None:
    # The published example, with the digest recorded before these keys existed.
    text = _tests_file_example()

    (case,) = _parsed(text).cases

    assert case.recorded_digest == "566001b23e66ef971bfc6e538bbe8dec23a2c754c6d83c5ffe6227ba0cef9e52"
    assert not case.stale
    assert dump_test_cases_document(TestCasesFile(1, (case,))) == text


def test_exports_and_candidate_ids_without_the_new_keys_are_unchanged() -> None:
    exported = export_cases([published_case()]).text
    candidate = make_candidate(
        "src/a.c", "f", TestCaseInputs(parameters={"a": "1"}), stubs=(StubSpec("s", "fixed", ("1",), "1"),)
    )

    assert hashlib.sha256(exported.encode()).hexdigest() == (
        "1f9ea7e6f6bc2f3ff31cbf48e788d941e67c4fd12e0af75a894f05d923c5135b"
    )
    assert candidate.candidate_id == "atg.fab7b7688875b9c5"


def test_the_new_keys_round_trip_the_file_and_count_in_the_digest() -> None:
    (case,) = _parsed(dump_test_cases_document(TestCasesFile(1, (FULL,)))).cases

    assert (case.stubs[0].expect_args, case.expected.call_order, case.stale) == (ARGS, ORDER, False)
    assert case == FULL
    digests = {c.content_digest for c in (FULL, _case({}, ORDER), _case(ARGS, ()), _case(ARGS, ORDER[::-1][1:]))}
    assert len(digests) == 4


@pytest.mark.parametrize(
    "where, value",
    [
        ("expect_args", ["5"]),
        ("expect_args", {"key": "5"}),
        ("expect_args", {"key": []}),
        ("expect_args", {"key": ["", " "]}),
        ("call_order", "hal_read"),
        ("call_order", ["hal_read", ""]),
        ("call_order", []),
    ],
)
def test_a_malformed_value_is_refused(where: str, value: object) -> None:
    stub: dict[str, object] = {"mode": "default"}
    expected: dict[str, object] = {}
    (stub if where == "expect_args" else expected)[where] = value
    entry = {
        "id": "c", "unit": "u.c", "function": "f", "inputs": {}, "expected": expected, "stubs": {"s": stub},
    }

    with pytest.raises(TcmError, match=where):
        parse_test_cases_document({"schema_version": "1", "test_cases": [entry]})


def test_the_csv_interchange_carries_them_and_only_then_adds_its_column() -> None:
    exported = export_cases([FULL, published_case()]).text

    imported = import_cases(exported)

    assert exported.splitlines()[0] == ",".join((*COLUMNS, "expected_call_order"))
    assert imported.digest_mismatches == ()
    assert [(c.case_id, c.expected.call_order, c.stubs[0].expect_args) for c in imported.cases] == [
        ("adc.scale.zero", (), {}),
        ("c.1", ORDER, ARGS),
    ]


def test_an_empty_order_typed_into_the_csv_is_refused() -> None:
    header, row = csv.reader(io.StringIO(export_cases([FULL]).text))
    edited = io.StringIO()
    csv.writer(edited, lineterminator="\n").writerows([header, [*row[:-1], "[]"]])

    with pytest.raises(TcmError, match="call_order"):
        import_cases(edited.getvalue())


def test_edits_copies_and_ranges_keep_them_and_only_an_order_edit_changes_the_order() -> None:
    document = TestCasesFile(1, (FULL,))
    changed = apply_edits(
        document,
        [
            CaseEdit("c.1", "src/a.c", "f", return_value="2", set_return=True),
            CaseEdit("c.2", "src/a.c", "f", copy_of="c.1"),
        ],
    )

    assert [(c.expected.call_order, c.stubs[0].expect_args) for c in changed.cases] == [(ORDER, ARGS)] * 2
    (ranged,) = expand_case(FULL, [RangedInput("a", ("3",))])
    assert (ranged.expected.call_order, ranged.stubs[0].expect_args) == (ORDER, ARGS)
    reordered = apply_edits(document, [CaseEdit("c.1", "src/a.c", "f", call_order=("hal_read",))])
    cleared = apply_edits(document, [CaseEdit("c.1", "src/a.c", "f", call_order=())])
    assert reordered.cases[0].expected.call_order == ("hal_read",)
    assert cleared.cases[0].expected.call_order == () and not cleared.cases[0].stale


def test_candidate_ids_and_the_portability_scan_see_the_expected_values() -> None:
    def candidate(args: dict[str, tuple[str, ...]]) -> str:
        stub = StubSpec("s", "default", expect_args=args)
        return make_candidate("src/a.c", "f", TestCaseInputs(), stubs=(stub,)).candidate_id

    assert len({candidate({}), candidate({"k": ("1",)}), candidate({"k": ("2",)})}) == 3
    issues = find_portability_issues([_case({"key": ("", "(int *)0x40000000")}, ())])
    assert [i.field_path for i in issues] == ["stubs.hal_read.expect_args.key[1]"]

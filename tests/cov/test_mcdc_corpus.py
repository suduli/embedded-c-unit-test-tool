# implements: TOOL-COV-210
"""The known-answer MC/DC corpus: hand-computed expectations against real GCC output.

`tests/cov/corpus/` holds the cases, the expectations and the capture
instructions. Every expectation was written before the GCC output it is
compared against; a disagreement is a finding to explain, never an edit.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

import pytest

from ectt.cov.gcov import read_gcov_document
from ectt.cov.mcdc import McdcResult, measure_mcdc
from tests.cov.corpus.corpus import (
    EXPECTED_DIR,
    REPO_ROOT,
    CorpusCase,
    CorpusError,
    analyze_case,
    case_from_dict,
    load_case,
    load_cases,
    measure_case,
)

OPTIMISED = REPO_ROOT / "tests" / "cov" / "fixtures" / "gcc14-corpus"

CAPTURED = ("coupled", "divergent", "matrix", "mcdc", "nested_full")

#: Captures that disagree with the hand-computed values. The expectation is
#: kept as written; corpus/README.md explains each disagreement.
FINDINGS = {
    "coupled": "GCC 14.4.0 masks the left operand of || when the right one was evaluated true: "
    "'a' is not credited false in (0,1,1), 6 of 8 outcomes, not the expected 7",
    "divergent": "the hand computation missed that arm 2 is evaluated in (0,1): its 'a' is shown "
    "false, 4 of 8 outcomes, not the expected 3",
}
NEW_CAPTURES = tuple(
    pytest.param(name, marks=pytest.mark.xfail(strict=True, reason=FINDINGS[name]))
    if name in FINDINGS
    else pytest.param(name)
    for name in ("coupled", "divergent", "matrix", "nested_full")
)


def _doctored(name: str, mutate: Callable[[dict[str, Any]], None]) -> CorpusCase:
    """A corpus case built from a deliberately broken expectation document."""
    raw = json.loads((EXPECTED_DIR / f"{name}.json").read_text(encoding="utf-8"))
    mutate(raw)
    return case_from_dict(raw)


def test_the_corpus_registry_is_complete() -> None:
    """verifies: TOOL-COV-210 — every corpus case loads and validates."""
    cases = load_cases()
    assert [c.name for c in cases] == sorted(CAPTURED)
    for case in cases:
        assert case.capture == "captured" and case.fixture is not None
        assert case.notes.strip()


def test_the_mcdc_case_matches_the_real_gcc14_output() -> None:
    """verifies: TOOL-COV-210 — the hand-computed mcdc table, measured for real."""
    case = load_case("mcdc")
    result = measure_case(case)
    assert (result.status, result.form, result.mechanism) == (
        "measured",
        "masking",
        "gcc -fcondition-coverage",
    )
    assert result.compiler_version == "14.4.0"
    assert result.complete
    assert [(u.function, u.reason) for u in result.unmeasured] == list(case.unmeasured)
    for expected in case.decisions:
        (measured,) = [d for d in result.decisions if d.function == expected.function]
        assert measured.line == expected.line
        assert [(c.index, c.expression, c.seen_true, c.seen_false) for c in measured.conditions] == [
            (c.index, c.expression, c.seen_true, c.seen_false) for c in expected.conditions
        ], f"{case.name}/{expected.function}: the capture disagrees with the hand-computed values"
        assert (measured.covered, measured.total) == (expected.covered, expected.total)
    assert (result.covered, result.total) == (12, 30)


@pytest.mark.parametrize("name", CAPTURED)
def test_every_case_states_a_complete_expectation(name: str) -> None:
    """verifies: TOOL-COV-210 — every condition carries its witness rationale."""
    case = load_case(name)
    for expected in case.decisions:
        assert expected.total == 2 * len(expected.conditions)
        assert all(condition.why.strip() for condition in expected.conditions)


@pytest.mark.parametrize("name", NEW_CAPTURES)
def test_a_new_capture_is_compared_through_measure_mcdc(name: str) -> None:
    """verifies: TOOL-COV-210 — the hand-computed values against real GCC 14.4.0."""
    case = load_case(name)
    result = measure_case(case)
    assert result.status == "measured"
    for expected in case.decisions:
        (measured,) = [d for d in result.decisions if d.function == expected.function]
        assert [(c.expression, c.seen_true, c.seen_false) for c in measured.conditions] == [
            (c.expression, c.seen_true, c.seen_false) for c in expected.conditions
        ], f"{case.name}/{expected.function}: a disagreement with the hand-computed values is a finding"
        assert (measured.covered, measured.total) == (expected.covered, expected.total)
    assert [(u.function, u.reason) for u in result.unmeasured] == list(case.unmeasured)


@pytest.mark.parametrize(
    ("name", "conditions", "covered"),
    [
        ("coupled", (True, False, True, True, True, True, True, False), 6),
        ("divergent", (True, True, True, False, False, True, False, False), 4),
    ],
)
def test_the_disagreeing_captures_read_what_gcc_recorded(
    name: str, conditions: tuple[bool, ...], covered: int
) -> None:
    """verifies: TOOL-COV-210 — pins the real values beside the strict xfail."""
    case = load_case(name)
    (measured,) = measure_case(case).decisions
    assert tuple(flag for c in measured.conditions for flag in (c.seen_true, c.seen_false)) == conditions
    assert (measured.covered, measured.total) == (covered, 8)


def _measure_optimised(name: str, folder: str) -> McdcResult:
    case = load_case(name)
    document = read_gcov_document((OPTIMISED / folder / f"{name}.gcov.json").read_bytes())
    return measure_mcdc(document, case.c_file.name, decisions=analyze_case(case))


@pytest.mark.parametrize("name", CAPTURED)
def test_at_plain_o2_gcc_records_nothing_and_nothing_is_claimed(name: str) -> None:
    """verifies: TOOL-COV-080 — the static functions are folded into main at -O2."""
    result = _measure_optimised(name, "O2")
    assert (result.status, result.reason) == ("unmeasured", "no_condition_data")
    assert (result.covered, result.total) == (None, None)


@pytest.mark.parametrize("name", CAPTURED)
def test_at_o2_with_functions_kept_the_records_do_not_match_the_source(name: str) -> None:
    """verifies: TOOL-COV-080 — GCC merges conditions at -O2, so source decisions
    are not matched, no direction is known and the result is not complete."""
    result = _measure_optimised(name, "O2-noipa")
    assert not result.complete
    assert any(u.reason == "no_condition_record" for u in result.unmeasured)
    unnamed = [d for d in result.decisions if d.expression is None]
    assert unnamed
    assert all(c.seen_true is None and c.seen_false is None for d in unnamed for c in d.conditions)


def test_a_condition_index_out_of_range_is_refused() -> None:
    """Error case: an expectation beyond the decision's conditions is named."""

    def break_index(raw: dict[str, Any]) -> None:
        raw["decisions"][0]["conditions"][0]["index"] = 9

    with pytest.raises(CorpusError) as refused:
        _doctored("matrix", break_index)
    assert refused.value.reason == "condition_index_out_of_range"


def test_a_missing_field_is_refused() -> None:
    """Error case: an expectation without its decision expression is named."""

    def drop_expression(raw: dict[str, Any]) -> None:
        del raw["decisions"][0]["expression"]

    with pytest.raises(CorpusError) as refused:
        _doctored("matrix", drop_expression)
    assert refused.value.reason == "missing_case_field"


def test_an_expression_drift_from_the_analyzer_is_refused() -> None:
    """Error case: an expectation naming a condition the analyzer does not read."""

    def rename_condition(raw: dict[str, Any]) -> None:
        raw["decisions"][0]["conditions"][0]["expression"] = "x"

    with pytest.raises(CorpusError) as refused:
        _doctored("matrix", rename_condition)
    assert refused.value.reason == "expression_mismatch"


def test_a_captured_case_without_its_fixture_is_refused() -> None:
    """Error case: a capture state naming a fixture that does not exist."""

    def point_nowhere(raw: dict[str, Any]) -> None:
        raw["capture"] = "captured"
        raw["fixture"] = "tests/cov/fixtures/gcc14-corpus/absent.gcov.json"

    with pytest.raises(CorpusError) as refused:
        _doctored("matrix", point_nowhere)
    assert refused.value.reason == "fixture_missing"

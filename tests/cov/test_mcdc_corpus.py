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

from tests.cov.corpus.corpus import (
    EXPECTED_DIR,
    CorpusCase,
    CorpusError,
    case_from_dict,
    load_case,
    load_cases,
    measure_case,
)

CAPTURED = ("mcdc",)
PENDING = ("coupled", "divergent", "matrix", "nested_full")


def _doctored(name: str, mutate: Callable[[dict[str, Any]], None]) -> CorpusCase:
    """A corpus case built from a deliberately broken expectation document."""
    raw = json.loads((EXPECTED_DIR / f"{name}.json").read_text(encoding="utf-8"))
    mutate(raw)
    return case_from_dict(raw)


def test_the_corpus_registry_is_complete() -> None:
    """verifies: TOOL-COV-210 — every corpus case loads and validates."""
    cases = load_cases()
    assert [c.name for c in cases] == sorted((*CAPTURED, *PENDING))
    by_name = {c.name: c for c in cases}
    assert by_name["mcdc"].capture == "captured" and by_name["mcdc"].fixture is not None
    for name in PENDING:
        assert by_name[name].capture == "pending" and by_name[name].fixture is None
        assert by_name[name].notes.strip()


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


@pytest.mark.parametrize("name", PENDING)
def test_pending_cases_state_what_the_capture_must_show(name: str) -> None:
    """verifies: TOOL-COV-210 — a pending case records a complete expectation."""
    case = load_case(name)
    assert case.capture == "pending"
    for expected in case.decisions:
        assert expected.total == 2 * len(expected.conditions)
        assert all(condition.why.strip() for condition in expected.conditions)


@pytest.mark.parametrize("name", PENDING)
def test_a_new_capture_is_compared_through_measure_mcdc(name: str) -> None:
    """verifies: TOOL-COV-210 — the comparison activates when the capture lands.

    The captures need the gcc:14 container (commands in corpus/README.md);
    Docker was not running when this corpus was written, so the cases stay
    pending and this test skips until then.
    """
    case = load_case(name)
    if case.fixture is None:
        pytest.skip("gcc:14 capture pending: Docker was unavailable when this corpus was written")
    result = measure_case(case)
    assert result.status == "measured"
    for expected in case.decisions:
        (measured,) = [d for d in result.decisions if d.function == expected.function]
        assert [(c.expression, c.seen_true, c.seen_false) for c in measured.conditions] == [
            (c.expression, c.seen_true, c.seen_false) for c in expected.conditions
        ], f"{case.name}/{expected.function}: a disagreement with the hand-computed values is a finding"
        assert (measured.covered, measured.total) == (expected.covered, expected.total)
    assert [(u.function, u.reason) for u in result.unmeasured] == list(case.unmeasured)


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

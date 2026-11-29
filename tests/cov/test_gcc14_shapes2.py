# implements: TOOL-COV-070
"""Condition directions on more C shapes, against real GCC 14.4.0 output.

Every function in the fixture is called exactly once with known values (the
loop condition of ``double_negate_loop`` evaluates three times), so a
reported direction must be a value the condition AS WRITTEN really had, or
``None`` (unknown). Captured with the gcc:14 container — see
fixtures/gcc14-shapes2/README.md for the commands and the record shapes.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from ectt.ana.frontend import parse
from ectt.ana.interface import extract
from ectt.cov.errors import CoverageParseError
from ectt.cov.gcov import read_gcov_document
from ectt.cov.mcdc import measure_mcdc

FIXTURES = Path(__file__).parent / "fixtures" / "gcc14-shapes2"
T, F = True, False

#: The value(s) each condition AS WRITTEN really had, in source order.
REAL: dict[str, list[set[bool]]] = {
    "nested_ternary": [{T}, {T}],
    "negated_ternary": [{F}],
    "macro_negated": [{F}],
    "macro_negated_both": [{T}, {F}],
    "compare_chain": [{T}, {F}],
    "negated_compare": [{F}],
    "double_negate_loop": [{T, F}, {T}],
    "switch_in_condition": [{T}],
    "bool_condition": [{T}, {T}],
    "pointer_condition": [{T}, {T}, {T}],
}

#: The pinned statuses where the attribution rule is certain.
EXACT: dict[str, list[tuple[bool, bool]]] = {
    "nested_ternary": [(T, F), (T, F)],
    "macro_negated": [(F, T)],
    "macro_negated_both": [(F, F), (F, T)],
    "compare_chain": [(T, F), (F, F)],
    "negated_compare": [(F, T)],
    "double_negate_loop": [(T, T), (T, F)],
    "switch_in_condition": [(T, F)],
    "bool_condition": [(T, F), (T, F)],
    "pointer_condition": [(T, F), (T, F), (T, F)],
}


def _measure() -> Any:
    unit = extract(parse(FIXTURES / "shapes2.c", args=["-std=gnu11"]), working_directory=FIXTURES)
    document = read_gcov_document((FIXTURES / "shapes2.gcov.json").read_bytes())
    return measure_mcdc(document, "shapes2.c", decisions=unit.decisions)


def _by_function(result: Any) -> dict[str, list[Any]]:
    """A function's decisions in line order (nested_ternary has two)."""
    grouped: dict[str, list[Any]] = {}
    for decision in result.decisions:
        if decision.function:
            grouped.setdefault(decision.function, []).append(decision)
    return grouped


def test_a_reported_direction_is_a_real_value_or_unknown() -> None:
    """verifies: TOOL-COV-070 — no direction contradicts the value really passed."""
    result = _measure()
    checked = 0
    for function, decisions in _by_function(result).items():
        values = REAL.get(function)
        if values is None:
            continue
        for decision in decisions:
            for condition in decision.conditions:
                for value, seen in ((T, condition.seen_true), (F, condition.seen_false)):
                    if seen and value not in values[condition.index]:
                        raise AssertionError((function, condition.expression, value))
                    if seen:
                        checked += 1
    assert checked >= 15  # every shown direction was checked against a real value


@pytest.mark.parametrize("name", sorted(EXACT))
def test_the_certain_directions_are_pinned_exactly(name: str) -> None:
    """verifies: TOOL-COV-070 — macro negation, comparisons, !!, bool and pointers."""
    decisions = _by_function(_measure())[name]
    statuses = [(c.seen_true, c.seen_false) for d in decisions for c in d.conditions]
    assert statuses == EXACT[name]


def test_a_negated_ternary_stays_unknown() -> None:
    """GCC may swap a negated ternary's arms; the direction is None, never a guess."""
    (decision,) = _by_function(_measure())["negated_ternary"]
    assert [(c.seen_true, c.seen_false) for c in decision.conditions] == [(None, None)]


def test_a_ternary_flattened_into_its_condition_is_unmatched_and_unknown() -> None:
    """verifies: TOOL-COV-080 — GCC flattens ``(a ? b : c) && a`` into one record;
    the source decisions read unmeasured and the record carries no direction."""
    result = _measure()
    assert [(u.function, u.reason) for u in result.unmeasured] == [
        ("ternary_condition", "no_condition_record"),
        ("ternary_condition", "no_condition_record"),
    ]
    (unnamed,) = [d for d in result.decisions if d.expression is None]
    assert len(unnamed.conditions) == 3
    assert all(c.seen_true is None and c.seen_false is None for c in unnamed.conditions)


def test_a_switch_itself_produces_no_record() -> None:
    """Only the `if` inside the case is tracked; no decision exists for the switch."""
    assert "switch" not in _by_function(_measure())


def test_a_doctored_record_is_refused_by_the_reader() -> None:
    """Error case: covered above count never reaches the direction logic."""
    raw: dict[str, Any] = json.loads((FIXTURES / "shapes2.gcov.json").read_text(encoding="utf-8"))
    record = next(line for line in raw["files"][0]["lines"] if line.get("conditions"))["conditions"][0]
    record["covered"] = record["count"] + 1
    with pytest.raises(CoverageParseError) as refused:
        read_gcov_document(json.dumps(raw))
    assert refused.value.reason == "covered_above_count"


def test_an_unknown_file_is_unmeasured() -> None:
    """Error case: a file the document does not carry is named, not guessed."""
    unit = extract(parse(FIXTURES / "shapes2.c", args=["-std=gnu11"]), working_directory=FIXTURES)
    document = read_gcov_document((FIXTURES / "shapes2.gcov.json").read_bytes())
    result = measure_mcdc(document, "other.c", decisions=unit.decisions)
    assert (result.status, result.reason) == ("unmeasured", "no_data_for_file")

# implements: TOOL-COV-110, TOOL-COV-050
"""Seeded property tests for MC/DC records through the merge (B7).

Tests only; no src/ edits. Condition records are generated from a fixed seed
(``random.Random(SEED)``) so a failure reproduces exactly; no wall clock,
no network. Properties, not snapshots:

- order independence: the same runs merged in any order give identical
  condition records, identical measured MC/DC totals and identical exclusions;
- presence conservation: a merged condition never counts more covered
  outcomes than its record's count, a term is not-covered in the merge
  exactly when it was not-covered in EVERY contributing run, and the record
  count itself is per-decision (two outcomes per condition, equal across
  runs — a disagreement is refused, never averaged away);
- quarantine: a run recorded as crashed stays out of the aggregate whatever
  the run order.
"""

from __future__ import annotations

import random
from typing import Any

import pytest

from ectt.cov.errors import CoverageError
from ectt.cov.gcov import read_gcov_document
from ectt.cov.mcdc import measure_mcdc
from ectt.cov.merge import RunCoverage, merge_run_coverage

SEED = 20261128
RUNS = 4
SHUFFLES = 4
SHARED = "shared.c"


def _rng() -> random.Random:
    return random.Random(SEED)


def _random_record(rng: random.Random, terms: int) -> dict[str, Any]:
    """A valid condition record: covered = count - |nct| - |ncf|, indexes in range."""
    count = 2 * terms
    universe = list(range(terms))
    nct = sorted(rng.sample(universe, rng.randint(0, terms)))
    ncf = sorted(rng.sample(universe, rng.randint(0, terms)))
    return {"count": count, "covered": count - len(nct) - len(ncf), "not_covered_true": nct, "not_covered_false": ncf}


def _layout(rng: random.Random, lines: int) -> list[tuple[int, int]]:
    """The shared decision layout: (line_number, terms) — identical in every run."""
    return [(number, rng.randint(1, 4)) for number in range(1, lines + 1)]


def _run_document(rng: random.Random, name: str, layout: list[tuple[int, int]]) -> dict[str, Any]:
    lines = [
        {
            "line_number": number,
            "count": 1,
            "unexecuted_block": False,
            "function_name": "f",
            "conditions": [_random_record(rng, terms)],
        }
        for number, terms in layout
    ]
    return {
        "format_version": "2",
        "gcc_version": "14.4.0",
        "data_file": f"{name}.o",
        "files": [{"file": name, "lines": lines}],
    }


def _runs(rng: random.Random, layout: list[tuple[int, int]]) -> list[RunCoverage]:
    return [
        RunCoverage(
            test_id=f"t{index}",
            outcome="pass",
            completeness="complete",
            document=read_gcov_document(_run_document(rng, SHARED, layout)),
        )
        for index in range(RUNS)
    ]


def _shared_records(merged: Any) -> dict[int, tuple[int, int, tuple[int, ...], tuple[int, ...]]]:
    """line_number -> (count, covered, not_covered_true, not_covered_false) of SHARED."""
    (file,) = [f for f in merged.document.files if f.file == SHARED]
    return {
        line.line_number: (
            record.count,
            record.covered,
            record.not_covered_true,
            record.not_covered_false,
        )
        for line in file.lines
        for record in line.conditions[:1]
    }


def _contributing(runs: list[RunCoverage], line_number: int) -> list[Any]:
    return [
        record
        for run in runs
        for file in run.document.files
        if file.file == SHARED
        for line in file.lines
        if line.line_number == line_number
        for record in line.conditions
    ]


def _merge_orders(runs: list[RunCoverage], rng: random.Random) -> list[list[RunCoverage]]:
    orders = [list(runs)]
    for _ in range(SHUFFLES):
        shuffled = list(runs)
        rng.shuffle(shuffled)
        orders.append(shuffled)
    return orders


def test_merged_mc_dc_records_are_order_independent_and_conservative() -> None:
    """verifies: TOOL-COV-110 — same runs in any order, identical conservative records."""
    rng = _rng()
    layout = _layout(rng, 4)
    runs = _runs(rng, layout)
    merged_orders = [_shared_records(merge_run_coverage(order)) for order in _merge_orders(runs, rng)]
    first = merged_orders[0]
    for other in merged_orders[1:]:
        assert other == first
    for line_number, (count, covered, nct, ncf) in first.items():
        terms = dict(layout)[line_number]
        assert count == 2 * terms, "the record count is per decision, not summed over runs"
        contributing = _contributing(runs, line_number)
        assert nct == tuple(sorted(set.intersection(*(set(r.not_covered_true) for r in contributing)) or set()))
        assert ncf == tuple(sorted(set.intersection(*(set(r.not_covered_false) for r in contributing)) or set()))
        assert covered == count - len(nct) - len(ncf)
        assert covered <= count, f"{SHARED}:{line_number}: merged covered above count"


def test_measured_mc_dc_on_merged_records_is_order_independent() -> None:
    """verifies: TOOL-COV-050 — measure_mcdc over the aggregate never depends on run order."""
    rng = _rng()
    layout = _layout(rng, 4)
    runs = _runs(rng, layout)
    measured = []
    for order in _merge_orders(runs, rng):
        merged = merge_run_coverage(order)
        result = measure_mcdc(merged.document, SHARED)
        assert result.status == "measured"
        assert result.covered is not None and result.total is not None
        assert result.covered <= result.total
        measured.append((result.covered, result.total))
    assert all(totals == measured[0] for totals in measured[1:])


def test_a_crashed_run_is_excluded_regardless_of_order() -> None:
    """verifies: TOOL-COV-220 — the quarantine is order independent."""
    rng = _rng()
    layout = _layout(rng, 3)
    runs = _runs(rng, layout)
    runs.append(
        RunCoverage(
            test_id="crash",
            outcome="error",
            completeness="complete",
            document=read_gcov_document(_run_document(rng, "crashed.c", layout)),
        )
    )
    seen: set[frozenset[str]] = set()
    aggregates: list[dict[int, tuple[int, int, tuple[int, ...], tuple[int, ...]]]] = []
    for order in _merge_orders(runs, rng):
        merged = merge_run_coverage(order)
        seen.add(frozenset(excluded.test_id for excluded in merged.excluded))
        aggregates.append(_shared_records(merged))
    assert seen == {frozenset({"crash"})}
    assert all(one == aggregates[0] for one in aggregates[1:])
    assert all(name != "crashed.c" for name in (file.file for file in
                                                merge_run_coverage(runs).document.files))


def test_a_duplicated_test_id_is_refused_in_any_order() -> None:
    """Error case: the same test id twice is a named refusal, not a silent merge."""
    rng = _rng()
    layout = _layout(rng, 2)
    runs = _runs(rng, layout)
    twin = RunCoverage(
        test_id="t0",
        outcome="pass",
        completeness="complete",
        document=read_gcov_document(_run_document(rng, SHARED, layout)),
    )
    for order in _merge_orders([*runs, twin], rng):
        with pytest.raises(CoverageError) as refused:
            merge_run_coverage(order)
        assert refused.value.reason == "duplicate_test_id"


def test_a_condition_count_disagreement_is_refused_in_any_order() -> None:
    """Error case: records with different decision widths never merge into a guess."""
    rng = _rng()
    layout = _layout(rng, 2)
    runs = _runs(rng, layout)
    wider = read_gcov_document(_run_document(rng, SHARED, [(n, terms + 1) for n, terms in layout]))
    disagreeing = [*runs, RunCoverage(test_id="wide", outcome="pass", completeness="complete", document=wider)]
    for order in _merge_orders(disagreeing, rng):
        with pytest.raises(CoverageError) as refused:
            merge_run_coverage(order)
        assert refused.value.reason == "condition_count_mismatch"


def test_an_inconsistent_record_is_refused_by_the_reader() -> None:
    """Error case: covered above count never enters the pipeline at all."""
    payload = _run_document(_rng(), "bad.c", [(1, 2)])
    record = payload["files"][0]["lines"][0]["conditions"][0]
    record["covered"] = record["count"] + 1
    with pytest.raises(CoverageError) as refused:
        read_gcov_document(payload)
    assert refused.value.reason == "covered_above_count"

# implements: TOOL-COV-080, TOOL-COV-050
"""MC/DC condition records at -O2, pinned against real GCC 14.4.0 output.

The corpus -O2 captures live in fixtures/gcc14-corpus/{O2,O2-noipa} and are
pinned by tests/cov/test_mcdc_corpus.py; this module pins the POLARITY
fixtures at -O2 (plain and -fno-inline) and a volatile-argument variant,
captured 2026-11-29 (commands in fixtures/gcc14-o2/README.md).

The safety property pinned here: at -O2 no source decision ever gets a
claimed direction. Records either vanish (the value decisions), merge and
stop matching the source decision (unknown directions), or match while
showing nothing. No product behaviour is changed by this study.
"""

from __future__ import annotations

import json
from fractions import Fraction
from pathlib import Path
from typing import Any

import pytest

from ectt.ana.frontend import parse
from ectt.ana.interface import extract
from ectt.cov.errors import CoverageParseError
from ectt.cov.gcov import read_gcov_document
from ectt.cov.mcdc import measure_mcdc
from ectt.cov.thresholds import MetricThreshold, enforce_thresholds

GCC14 = Path(__file__).parent / "fixtures" / "gcc14"
O2 = Path(__file__).parent / "fixtures" / "gcc14-o2"
T, F = True, False

#: The value(s) each condition AS WRITTEN really had in polarity-var's -O0
#: run (volatile globals: va=0, vc=1, vd=0), in source order.
REAL: dict[str, list[set[bool]]] = {
    "n1": [{F}],
    "and_not": [{T}, {F}],
    "not_and": [{T}, {T}],
    "eq0": [{T}, {T}],
    "tern_not": [{F}],
    "nested": [{T}, {F}, {T}],
    "value_not_and": [{T}, {T}],
    "value_and_not": [{T}, {F}],
}


def _document(path: Path) -> Any:
    return read_gcov_document(path.read_bytes())


def _condition_view(path: Path) -> list[tuple[int, int, int, int, int]]:
    """(line, terms, covered, |not_covered_true|, |not_covered_false|) of every record."""
    document = _document(path)
    return [
        (line.line_number, record.count // 2, record.covered, len(record.not_covered_true), len(record.not_covered_false))
        for file in document.files
        for line in file.lines
        for record in line.conditions
    ]


def _measure(source: Path, document_path: Path, name: str) -> Any:
    unit = extract(parse(source, args=["-std=gnu11"]), working_directory=source.parent)
    return measure_mcdc(_document(document_path), name, decisions=unit.decisions)


@pytest.mark.parametrize("name", ["polarity1", "polarity2"])
def test_o2_plain_and_fno_inline_produce_identical_records(name: str) -> None:
    """Merging is intra-function optimisation: -fno-inline changes nothing."""
    assert _condition_view(O2 / f"{name}.gcov.json") == _condition_view(O2 / "no-inline" / f"{name}.gcov.json")


@pytest.mark.parametrize(
    ("document", "vanished_lines"),
    [("polarity1.gcov.json", (11, 12, 13)), ("polarity-var-o2.gcov.json", (18, 19))],
)
def test_at_o2_the_value_decisions_lose_their_records(document: str, vanished_lines: tuple[int, ...]) -> None:
    """verifies: TOOL-COV-080 — value && / || records do not exist at -O2."""
    lines = {line for line, _t, _c, _nt, _nf in _condition_view(O2 / document)}
    assert not lines & set(vanished_lines)


def test_at_o2_records_merge_and_stay_on_their_lines() -> None:
    """verifies: TOOL-COV-080 — fewer conditions per record, same source lines."""
    o0 = _condition_view(GCC14 / "polarity1.gcov.json")
    o2 = _condition_view(O2 / "polarity1.gcov.json")
    assert {line for line, *_ in o2} == {line for line, *_ in o0} - {11, 12, 13}
    assert len(o2) == 14 and all(terms <= 2 for _l, terms, _c, _nt, _nf in o2)
    o0_multi = {line for line, terms, *_ in o0 if terms > 1}
    merged = {(line, terms) for line, terms, *_ in o2 if line in o0_multi}
    assert merged == {(6, 1), (7, 1), (8, 1), (9, 1), (10, 1), (14, 1), (17, 2), (18, 1), (19, 1)}
    # every merged record shows nothing at -O2
    assert all(covered == 0 for _l, _t, covered, _nt, _nf in o2)


def test_through_measure_mcdc_no_o2_record_yields_a_source_direction() -> None:
    """verifies: TOOL-COV-050 — at -O2 the source decisions are never directed.

    The 1-condition source decisions still match a record, but it shows
    nothing (both directions False); merged records are unknown; the
    vanished and merged source decisions are no_condition_record.
    """
    result = _measure(GCC14 / "polarity1.c", O2 / "polarity1.gcov.json", "polarity1.c")
    assert (result.status, result.covered, result.total, result.complete) == ("measured", 0, 30, False)
    for decision in result.decisions:
        for condition in decision.conditions:
            if decision.expression is None:
                assert condition.seen_true is None and condition.seen_false is None
            else:
                # nothing is ever claimed: "not shown" (False) or unknown (None,
                # a negated ternary keeps its arm-swap uncertainty at -O2 too)
                assert not (condition.seen_true or condition.seen_false)
    reasons = sorted(u.reason for u in result.unmeasured)
    assert reasons.count("no_condition_record") == 12
    assert not any(u.reason == "over_condition_limit" for u in result.unmeasured)


def test_the_o0_reference_shows_the_real_directions() -> None:
    """verifies: TOOL-COV-070 — the -O0 run of the same volatile program is directed."""
    result = _measure(O2 / "polarity-var.c", O2 / "polarity-var-o0.gcov.json", "polarity-var.c")
    assert result.status == "measured"
    checked = 0
    for decision in result.decisions:
        values = REAL.get(decision.function or "")
        if values is None:
            continue
        for condition in decision.conditions:
            for value, seen in ((T, condition.seen_true), (F, condition.seen_false)):
                if seen and value not in values[condition.index]:
                    raise AssertionError((decision.function, condition.expression, value))
                if seen:
                    checked += 1
    assert checked >= 11
    # the value decisions whose records -O2 destroys exist here, directed
    by_function = {d.function: d for d in result.decisions if d.function}
    assert [(c.seen_true, c.seen_false) for c in by_function["value_not_and"].conditions] == [(T, F), (T, F)]
    assert [(c.seen_true, c.seen_false) for c in by_function["value_and_not"].conditions] == [(T, F), (F, T)]


def test_an_o2_minimum_would_pass_on_merged_records() -> None:
    """The exposure the proposal names: covered/total still evaluate at -O2.

    A configured mcdc minimum evaluates the merged records' 0/30 — here it
    FAILS (0 shown), but polarity-var's 0/14 fails the same way; the corpus
    -O2-noipa records DO show outcomes (matrix: 2 of 2), so a minimum can
    pass on optimised data with complete=False. Pinned with a synthetic
    totals mapping of that shape.
    """
    from ectt.cov.model import MetricTotals

    result = enforce_thresholds(
        {"mcdc": MetricTotals(covered=2, total=2)},
        [MetricThreshold(metric="mcdc", minimum=Fraction(1, 1))],
    )
    assert result.passed  # the threshold alone cannot see completeness


def test_a_doctored_o2_record_is_refused_by_the_reader() -> None:
    """Error case: covered above count never reaches the comparison."""
    raw: dict[str, Any] = json.loads((O2 / "polarity1.gcov.json").read_text(encoding="utf-8"))
    record = next(line for line in raw["files"][0]["lines"] if line.get("conditions"))["conditions"][0]
    record["covered"] = record["count"] + 1
    with pytest.raises(CoverageParseError) as refused:
        read_gcov_document(json.dumps(raw))
    assert refused.value.reason == "covered_above_count"


def test_an_unknown_file_is_unmeasured() -> None:
    """Error case: a file the document does not carry is named, not guessed."""
    result = _measure(GCC14 / "polarity1.c", O2 / "polarity1.gcov.json", "other.c")
    assert (result.status, result.reason) == ("unmeasured", "no_data_for_file")

# implements: TOOL-COV-050, TOOL-COV-060, TOOL-COV-070, TOOL-COV-110, TOOL-COV-130, TOOL-REP-050, TOOL-REP-140
"""Hand-written mutation battery for the MC/DC code (B7).

No product code is changed. Each mutant is a hand-written copy of one
critical MC/DC contract with a single seeded fault, executed in isolation
(the repo-established mutation-battery pattern). The real implementation is
the oracle: a mutant is killed when its outcome differs from the real
implementation on the same probe — a named refusal counts as an outcome.

Mutant selection: the condition-record sanity gate, the polarity restore,
the ternary arm-swap rule, the record-to-decision matching (ambiguity and
the probed limit boundary), the merge's condition-presence intersection, the
threshold totals of an unmeasured result, the report's direction wording and
the certification claim gate — the contracts whose silent fault would
overstate MC/DC.
"""

from __future__ import annotations

from fractions import Fraction
from typing import Any

import pytest

from ectt.ana.model import ConditionModel, DecisionModel
from ectt.cov.errors import CoverageError
from ectt.cov.gcov import read_gcov_document
from ectt.cov.justification import AnnotatedCoverage
from ectt.cov.mcdc import ConditionStatus, DecisionCoverage, McdcResult, measure_mcdc
from ectt.cov.merge import RunCoverage, merge_run_coverage
from ectt.cov.model import MetricTotals
from ectt.cov.thresholds import MetricThreshold, enforce_thresholds
from ectt.exh.results import finalize_result
from ectt.rep.certification import CertificationInputs, build_certification_report
from ectt.rep.errors import ReportModelError
from ectt.rep.html import render_html
from ectt.rep.model import CoverageEntry, build_report_model
from tests.rep.test_renderers import CLOCK, _result_set

_UNIT = "a.c"


def _payload(line: int, record: dict[str, Any], function: str | None = None) -> dict[str, Any]:
    entry: dict[str, Any] = {"line_number": line, "count": 1, "unexecuted_block": False, "conditions": [record]}
    if function is not None:
        entry["function_name"] = function
    return {
        "format_version": "2",
        "gcc_version": "14.4.0",
        "data_file": "a.o",
        "files": [{"file": _UNIT, "lines": [entry]}],
    }


def _record(count: int, covered: int, nct: list[int], ncf: list[int]) -> dict[str, Any]:
    return {"count": count, "covered": covered, "not_covered_true": nct, "not_covered_false": ncf}


def _decision(
    function: str = "f",
    kind: str = "if",
    line: int = 2,
    conds: tuple[tuple[str, bool, bool], ...] = (("a", False, False), ("b", False, False)),
) -> DecisionModel:
    """An analysis-model decision; condition tuples are (expression, constant, negated)."""
    return DecisionModel(
        function=function,
        kind=kind,
        line=line,
        column=1,
        start_line=line,
        end_line=line,
        expression=" && ".join(text for text, constant, _negated in conds if not constant) or "expr",
        conditions=tuple(
            ConditionModel(line=line, column=1, expression=text, constant=constant, negated=negated)
            for text, constant, negated in conds
        ),
    )


def _statuses(result: McdcResult) -> list[tuple[str | None, bool | None, bool | None]]:
    (decision,) = result.decisions
    return [(c.expression, c.seen_true, c.seen_false) for c in decision.conditions]


# --- M1: the condition-record sanity gate ----------------------------------------------------


def _real_record_gate(payload: dict[str, Any]) -> str:
    try:
        result = measure_mcdc(read_gcov_document(payload), _UNIT)
    except CoverageError as exc:
        return f"refused:{exc.reason}"
    if not result.decisions:
        return f"unmeasured:{result.reason}"
    return f"measured:{_statuses(result)}:{result.covered}"


def _m1_record_gate_dropped(payload: dict[str, Any]) -> str:
    """FAULT: the covered/count consistency check is removed."""
    record = payload["files"][0]["lines"][0]["conditions"][0]
    terms = record["count"] // 2
    statuses = [
        (i not in record["not_covered_true"], i not in record["not_covered_false"]) for i in range(terms)
    ]
    return f"measured:{[(None, t, f) for t, f in statuses]}:{record['covered']}"


# --- M2: the polarity restore ----------------------------------------------------------------


def _real_polarity(conds: tuple[tuple[str, bool, bool], ...]) -> str:
    record = _record(4, 3, [1], [])
    result = measure_mcdc(
        read_gcov_document(_payload(2, record, function="f")), _UNIT, decisions=(_decision(conds=conds),)
    )
    return f"{_statuses(result)}"


def _m2_polarity_restore_dropped(conds: tuple[tuple[str, bool, bool], ...]) -> str:
    """FAULT: GCC's inverted directions are reported as-is (no negation undo)."""
    record = _record(4, 3, [1], [])
    written = [c for c in _decision(conds=conds).conditions if not c.constant]
    # FAULT: the swap under source.negated is skipped
    statuses = [
        (written[i].expression, i not in record["not_covered_true"], i not in record["not_covered_false"])
        for i in range(record["count"] // 2)
    ]
    return f"{statuses}"


# --- M3: the ternary arm-swap rule -------------------------------------------------------------


def _real_ternary_swap() -> str:
    conds = (("x", False, True),)
    record = _record(2, 1, [0], [])  # one outcome not shown: consistent with covered=1
    result = measure_mcdc(
        read_gcov_document(_payload(2, record, function="f")),
        _UNIT,
        decisions=(_decision(kind="ternary", conds=conds),),
    )
    return f"{_statuses(result)}"


def _m3_ternary_swap_dropped() -> str:
    """FAULT: a ternary's directions are restored even though GCC may have swapped its arms."""
    # FAULT: the swappable rule is gone, the raw directions are reported as written
    statuses = [("x", False, True)]
    return f"{statuses}"


# --- M4: ambiguity is not guessed --------------------------------------------------------------


def _real_ambiguity() -> str:
    twins = (_decision(), _decision())
    result = measure_mcdc(
        read_gcov_document(_payload(2, _record(4, 3, [1], []), function="f")), _UNIT, decisions=twins
    )
    (record,) = result.decisions
    reasons = sorted(u.reason for u in result.unmeasured)
    return f"{record.expression}:{_statuses(result)}:{reasons}"


def _m4_ambiguity_guessed() -> str:
    """FAULT: two twins and one record are paired greedily instead of refused."""
    twins = (_decision(), _decision())
    record = _record(4, 3, [1], [])
    written = [c for c in twins[0].conditions if not c.constant]
    statuses = []
    for i in range(record["count"] // 2):
        true, false = i not in record["not_covered_true"], i not in record["not_covered_false"]
        if written[i].negated:
            true, false = false, true
        statuses.append((written[i].expression, true, false))
    return f"{'a && b'}:{statuses}:['no_condition_record']"


# --- M5: the probed limit boundary ---------------------------------------------------------------


def _wide_decision(terms: int) -> DecisionModel:
    return _decision(conds=tuple((f"c{i}", False, False) for i in range(terms)))


def _real_limit_boundary(max_conditions: int | None) -> str:
    wide = _wide_decision(64)
    payload = {"format_version": "2", "gcc_version": "14.4.0", "data_file": "a.o",
               "files": [{"file": _UNIT, "lines": [{"line_number": 9, "count": 1, "unexecuted_block": False}]}]}
    result = measure_mcdc(read_gcov_document(payload), _UNIT, decisions=(wide,), max_conditions=max_conditions)
    (skipped,) = result.unmeasured
    return f"{skipped.reason}"


def _m5_limit_boundary_off_by_one(max_conditions: int | None) -> str:
    """FAULT: the limit comparison is >=, so a decision AT the probed limit is 'over'."""
    if max_conditions is not None and max_conditions <= 64:
        return "over_condition_limit"
    return "no_condition_record"


# --- M6: an unmeasured result fabricates no total -----------------------------------------------


def _unmeasured() -> McdcResult:
    return McdcResult(file=_UNIT, status="unmeasured", reason="mcdc_not_available", compiler_version=None,
                      max_conditions=None, decisions_known=True)


def _real_totals_verdict(allow: tuple[str, ...]) -> tuple[bool, tuple[tuple[str, str], ...]]:
    result = enforce_thresholds(
        {"mcdc": MetricTotals(covered=0, total=None)},
        [MetricThreshold(metric="mcdc", minimum=Fraction(1, 1))],
        allow_not_applicable=allow,
    )
    return result.passed, tuple((e.metric, e.state) for e in result.evaluations)


def _m6_totals_fabricated(allow: tuple[str, ...]) -> tuple[bool, tuple[tuple[str, str], ...]]:
    """FAULT: an unmeasured result reports a fabricated 0/4 total."""
    result = enforce_thresholds(
        {"mcdc": MetricTotals(covered=0, total=4)},  # FAULT: total invented
        [MetricThreshold(metric="mcdc", minimum=Fraction(1, 1))],
        allow_not_applicable=allow,
    )
    return result.passed, tuple((e.metric, e.state) for e in result.evaluations)


# --- M7: condition presence intersects, never unions ---------------------------------------------


def _two_runs() -> list[RunCoverage]:
    first = read_gcov_document(_payload(5, _record(4, 2, [0], [1])))
    second = read_gcov_document(_payload(5, _record(4, 3, [], [1])))
    return [
        RunCoverage(test_id="t1", outcome="pass", completeness="complete", document=first),
        RunCoverage(test_id="t2", outcome="pass", completeness="complete", document=second),
    ]


def _real_merge_presence() -> str:
    merged = merge_run_coverage(_two_runs())
    (file,) = [f for f in merged.document.files if f.file == _UNIT]
    (line,) = [line for line in file.lines if line.line_number == 5]
    (record,) = line.conditions
    return f"{record.count}/{record.covered}:nct={list(record.not_covered_true)}:ncf={list(record.not_covered_false)}"


def _m7_merge_presence_union() -> str:
    """FAULT: a term is not-covered in the merge when ANY run had it not-covered."""
    first = read_gcov_document(_payload(5, _record(4, 2, [0], [1])))
    second = read_gcov_document(_payload(5, _record(4, 3, [], [1])))
    records = [f.lines[0].conditions[0] for f in (first.files[0], second.files[0])]
    count = records[0].count + records[1].count
    # FAULT: union of the not-covered sets
    nct = sorted(set(records[0].not_covered_true) | set(records[1].not_covered_true))
    ncf = sorted(set(records[0].not_covered_false) | set(records[1].not_covered_false))
    return f"{count}/{count - len(nct) - len(ncf)}:nct={nct}:ncf={ncf}"


# --- M8: the direction wording -------------------------------------------------------------------


def _page_model() -> Any:
    return build_report_model(
        _result_set((finalize_result("t.a", "pass", "ab" * 32),)),
        coverage=(CoverageEntry(unit=_UNIT, covered=1, total=2),),
        clock=CLOCK,
    )


def _measured_with_false() -> McdcResult:
    return McdcResult(
        file=_UNIT,
        status="measured",
        reason=None,
        compiler_version="14.4.0",
        max_conditions=64,
        decisions_known=True,
        decisions=(
            DecisionCoverage(
                file=_UNIT,
                function="and2",
                line=2,
                expression="a && b",
                conditions=(ConditionStatus(index=0, expression="a", seen_true=True, seen_false=True),
                            ConditionStatus(index=1, expression="b", seen_true=True, seen_false=False)),
                covered=3,
            ),
        ),
    )


def _real_direction_words() -> tuple[bool, bool]:
    page = render_html(_page_model(), AnnotatedCoverage(files=()), {}, mcdc=_measured_with_false())
    return "never" in page.lower(), "not shown" in page


def _m8_direction_words_overstated() -> tuple[bool, bool]:
    """FAULT: a False direction is worded 'never true' — what the records cannot say."""
    words = {True: "shown", False: "never true", None: "unknown"}  # FAULT
    page_parts = [f"<td>{words[False]}</td>"]
    joined = "".join(page_parts)
    return "never" in joined.lower(), "not shown" in joined


# --- M9: the certification MC/DC claim gate -------------------------------------------------------


def _claim_inputs() -> CertificationInputs:
    return CertificationInputs(mcdc=_unmeasured())


def _real_claim_gate() -> str:
    try:
        report = build_certification_report(_claim_inputs(), claims=("mcdc_measured",))
        return f"claims:{report.claims}"
    except ReportModelError as exc:
        return f"refused:{exc.reason}"


def _m9_claim_gate_dropped() -> str:
    """FAULT: any supplied MC/DC result supports the claim, status unchecked."""
    if _claim_inputs().mcdc is not None:  # FAULT: the unmeasured status is not checked
        return "claims:['mcdc_measured']"
    return "refused:claim_not_supported"


# --- the battery ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("real", "mutant", "probe"),
    [
        (_real_record_gate, _m1_record_gate_dropped, _payload(2, _record(4, 4, [0], []))),
        (_real_polarity, _m2_polarity_restore_dropped, (("a", False, False), ("b", False, True))),
        (_real_ternary_swap, _m3_ternary_swap_dropped, None),
        (_real_ambiguity, _m4_ambiguity_guessed, None),
        (_real_limit_boundary, _m5_limit_boundary_off_by_one, 64),
        (_real_totals_verdict, _m6_totals_fabricated, ()),
        (_real_merge_presence, _m7_merge_presence_union, None),
        (_real_direction_words, _m8_direction_words_overstated, None),
        (_real_claim_gate, _m9_claim_gate_dropped, None),
    ],
    ids=["m1-record-sanity", "m2-polarity", "m3-ternary-swap", "m4-ambiguity", "m5-limit-boundary",
         "m6-fabricated-total", "m7-merge-union", "m8-wording", "m9-claim-gate"],
)
def test_every_mc_dc_mutant_is_killed(real: Any, mutant: Any, probe: Any) -> None:
    """verifies: TOOL-COV-050 — each fault produces a different outcome than the oracle."""
    outcome = real(probe) if probe is not None else real()
    killed = mutant(probe) if probe is not None else mutant()
    assert outcome != killed


# the oracle's own outcomes, pinned so a probe that stops discriminating is visible


def test_the_oracle_outcomes_are_the_contracts() -> None:
    assert _real_record_gate(_payload(2, _record(4, 4, [0], []))) == "refused:inconsistent_condition_record"
    assert _real_polarity((("a", False, False), ("b", False, True))) == str(
        [("a", True, True), ("b", True, False)]
    )
    assert _real_ternary_swap() == str([("x", None, None)])
    assert _real_ambiguity() == (
        "None:[(None, None, None), (None, None, None)]:['ambiguous_record', 'ambiguous_record']"
    )
    assert _real_limit_boundary(64) == "no_condition_record"
    assert _real_totals_verdict(()) == (False, (("mcdc", "no_data"),))
    assert _real_totals_verdict(("mcdc",)) == (True, (("mcdc", "not_applicable"),))
    assert _real_merge_presence() == "4/3:nct=[]:ncf=[1]"
    assert _real_direction_words() == (False, True)
    assert _real_claim_gate() == "refused:claim_not_supported"

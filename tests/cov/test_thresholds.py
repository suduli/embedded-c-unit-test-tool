# implements: TOOL-COV-130
"""Coverage threshold enforcement (WP-COV-03)."""

from __future__ import annotations

from fractions import Fraction

import pytest

from ectt.cov.errors import CoverageError
from ectt.cov.mcdc import ConditionStatus, DecisionCoverage, McdcResult, mcdc_totals
from ectt.cov.model import MetricTotals
from ectt.cov.thresholds import MetricThreshold, ThresholdResult, enforce_thresholds


def test_metric_below_threshold_fails() -> None:
    """verifies: TOOL-COV-130 — a metric below its minimum fails with exact values."""
    result = enforce_thresholds(
        {"statements": MetricTotals(covered=3, total=4)},
        [MetricThreshold(metric="statements", minimum=Fraction(4, 5))],
    )
    assert result.passed is False
    (evaluation,) = result.evaluations
    assert evaluation.state == "fail"
    assert evaluation.covered == 3 and evaluation.total == 4


def test_metric_at_threshold_passes() -> None:
    result = enforce_thresholds(
        {"statements": MetricTotals(covered=4, total=5)},
        [MetricThreshold(metric="statements", minimum=Fraction(4, 5))],
    )
    assert result.passed is True
    assert result.evaluations[0].state == "pass"


def test_metric_above_threshold_passes() -> None:
    result = enforce_thresholds(
        {"branches": MetricTotals(covered=9, total=10)},
        [MetricThreshold(metric="branches", minimum=Fraction(4, 5))],
    )
    assert result.passed is True


def test_overall_passed_is_false_when_any_metric_fails() -> None:
    result = enforce_thresholds(
        {
            "statements": MetricTotals(covered=10, total=10),
            "branches": MetricTotals(covered=1, total=3),
        },
        [
            MetricThreshold(metric="statements", minimum=Fraction(1, 1)),
            MetricThreshold(metric="branches", minimum=Fraction(1, 2)),
        ],
    )
    assert result.passed is False
    assert [e.state for e in result.evaluations] == ["pass", "fail"]


def test_unconfigured_metric_is_not_enforced() -> None:
    """Only configured metrics are evaluated; a configured metric without
    totals is a caller error (named), never a silent skip."""
    result = enforce_thresholds(
        {
            "statements": MetricTotals(covered=0, total=10),
            "branches": MetricTotals(covered=4, total=4),
        },
        [MetricThreshold(metric="branches", minimum=Fraction(1, 1))],
    )
    assert result.passed is True
    assert [e.metric for e in result.evaluations] == ["branches"]
    assert result.evaluations[0].state == "pass"


def test_configured_metric_without_totals_is_refused() -> None:
    with pytest.raises(CoverageError) as exc_info:
        enforce_thresholds(
            {"statements": MetricTotals(covered=0, total=10)},
            [MetricThreshold(metric="branches", minimum=Fraction(1, 1))],
        )
    assert exc_info.value.reason == "missing_metric_totals"


_EMPTY = {
    "statements": MetricTotals(covered=0, total=0),
    "branches": MetricTotals(covered=0, total=None),
}
_BOTH = [
    MetricThreshold(metric="statements", minimum=Fraction(1, 1)),
    MetricThreshold(metric="branches", minimum=Fraction(1, 1)),
]


def test_empty_metric_fails_by_default() -> None:
    """An empty or broken coverage run must not pass a required threshold."""
    result = enforce_thresholds(_EMPTY, _BOTH)
    assert result.passed is False
    assert [e.state for e in result.evaluations] == ["no_data", "no_data"]


def test_empty_metric_passes_only_when_explicitly_allowed() -> None:
    result = enforce_thresholds(_EMPTY, _BOTH, allow_not_applicable={"statements", "branches"})
    assert result.passed is True
    assert [e.state for e in result.evaluations] == ["not_applicable", "not_applicable"]


def test_allowing_one_metric_does_not_excuse_the_other() -> None:
    result = enforce_thresholds(_EMPTY, _BOTH, allow_not_applicable={"branches"})
    assert result.passed is False
    assert [e.state for e in result.evaluations] == ["no_data", "not_applicable"]


def test_allow_does_not_hide_a_real_failure() -> None:
    result = enforce_thresholds(
        {"statements": MetricTotals(covered=1, total=4)},
        [MetricThreshold(metric="statements", minimum=Fraction(1, 2))],
        allow_not_applicable={"statements"},
    )
    assert result.passed is False
    assert result.evaluations[0].state == "fail"


def test_unknown_metric_in_allow_list_is_refused() -> None:
    with pytest.raises(CoverageError) as exc_info:
        enforce_thresholds(_EMPTY, _BOTH, allow_not_applicable={"conditions"})
    assert exc_info.value.reason == "unknown_metric"


def test_unknown_metric_is_refused() -> None:
    with pytest.raises(CoverageError) as exc_info:
        MetricThreshold(metric="conditions", minimum=Fraction(1, 2))
    assert exc_info.value.reason == "unknown_metric"


def test_minimum_outside_unit_interval_is_refused() -> None:
    with pytest.raises(CoverageError) as exc_info:
        MetricThreshold(metric="statements", minimum=Fraction(3, 2))
    assert exc_info.value.reason == "minimum_out_of_range"
    with pytest.raises(CoverageError) as exc_info:
        MetricThreshold(metric="statements", minimum=Fraction(-1, 10))
    assert exc_info.value.reason == "minimum_out_of_range"


def test_non_fraction_minimum_is_refused() -> None:
    with pytest.raises(CoverageError) as exc_info:
        MetricThreshold(metric="statements", minimum=0.8)  # type: ignore[arg-type]
    assert exc_info.value.reason == "invalid_minimum_type"


def test_missing_metric_totals_is_refused() -> None:
    with pytest.raises(CoverageError) as exc_info:
        enforce_thresholds({}, [MetricThreshold(metric="statements", minimum=Fraction(1, 2))])
    assert exc_info.value.reason == "missing_metric_totals"


def test_evaluation_dict_is_canonical_and_ordered() -> None:
    result = enforce_thresholds(
        {
            "statements": MetricTotals(covered=4, total=5),
            "branches": MetricTotals(covered=3, total=4),
        },
        [
            MetricThreshold(metric="statements", minimum=Fraction(3, 4)),
            MetricThreshold(metric="branches", minimum=Fraction(1, 2)),
        ],
    )
    assert isinstance(result, ThresholdResult)
    dumped = result.to_dict()
    assert [e["metric"] for e in dumped["evaluations"]] == ["statements", "branches"]
    assert dumped["evaluations"][0]["minimum"] == "3/4"
    assert dumped["passed"] is True


# --- MC/DC thresholds (TOOL-COV-130 with TOOL-COV-050) -------------------------------------------


def _measured_mcdc() -> McdcResult:
    """A measured result equivalent to mcdc.c's and2: 3 of 4 outcomes."""
    return McdcResult(
        file="mcdc.c",
        status="measured",
        reason=None,
        compiler_version="14.4.0",
        max_conditions=64,
        decisions_known=True,
        decisions=(
            DecisionCoverage(
                file="mcdc.c",
                function="and2",
                line=2,
                expression="a && b",
                conditions=(
                    ConditionStatus(index=0, expression="a", seen_true=True, seen_false=True),
                    ConditionStatus(index=1, expression="b", seen_true=True, seen_false=False),
                ),
                covered=3,
            ),
        ),
    )


def _unmeasured_mcdc(reason: str) -> McdcResult:
    return McdcResult(
        file="mcdc.c",
        status="unmeasured",
        reason=reason,
        compiler_version=None,
        max_conditions=None,
        decisions_known=True,
    )


def test_a_measured_mcdc_passes_and_fails_on_its_exact_fraction() -> None:
    """verifies: TOOL-COV-130 — the mcdc metric evaluates like every other metric."""
    totals = mcdc_totals(_measured_mcdc())
    assert (totals.covered, totals.total) == (3, 4)
    passing = enforce_thresholds({"mcdc": totals}, [MetricThreshold(metric="mcdc", minimum=Fraction(3, 4))])
    assert passing.passed and passing.evaluations[0].state == "pass"
    failing = enforce_thresholds({"mcdc": totals}, [MetricThreshold(metric="mcdc", minimum=Fraction(1, 1))])
    assert not failing.passed and failing.evaluations[0].state == "fail"


@pytest.mark.parametrize("reason", ["mcdc_not_available", "no_condition_data", "no_coverage_data"])
def test_an_unavailable_or_unmeasured_mcdc_fails_a_configured_minimum(reason: str) -> None:
    """verifies: TOOL-COV-130 — no measured MC/DC data never passes a required minimum."""
    totals = mcdc_totals(_unmeasured_mcdc(reason))
    assert totals.total is None
    result = enforce_thresholds({"mcdc": totals}, [MetricThreshold(metric="mcdc", minimum=Fraction(1, 1))])
    assert not result.passed
    assert [(e.metric, e.state, e.covered, e.total) for e in result.evaluations] == [("mcdc", "no_data", 0, None)]


def test_a_configured_mcdc_minimum_passes_when_the_project_allows_not_applicable() -> None:
    """verifies: TOOL-COV-130 — the explicit not-applicable allowance is the only pass."""
    totals = mcdc_totals(_unmeasured_mcdc("mcdc_not_available"))
    result = enforce_thresholds(
        {"mcdc": totals},
        [MetricThreshold(metric="mcdc", minimum=Fraction(1, 1))],
        allow_not_applicable=("mcdc",),
    )
    assert result.passed
    assert [(e.metric, e.state) for e in result.evaluations] == [("mcdc", "not_applicable")]


def test_thresholds_without_mcdc_keep_working_unchanged() -> None:
    """verifies: TOOL-COV-130 — a metrics mapping without mcdc serves the old configs."""
    result = enforce_thresholds(
        {"statements": MetricTotals(covered=4, total=5)},
        [MetricThreshold(metric="statements", minimum=Fraction(4, 5))],
    )
    assert result.passed
    assert [e.metric for e in result.evaluations] == ["statements"]


def test_a_configured_mcdc_without_totals_is_refused() -> None:
    """Error case: an mcdc minimum with no totals supplied is a named error."""
    with pytest.raises(CoverageError) as exc_info:
        enforce_thresholds({}, [MetricThreshold(metric="mcdc", minimum=Fraction(1, 1))])
    assert exc_info.value.reason == "missing_metric_totals"

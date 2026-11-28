# implements: TOOL-REP-050, TOOL-COV-060
"""The HTML report's MC/DC detail section (WP-REP-04).

A condition's directions are worded "shown" / "not shown" / "unknown": a
False means the condition was not SHOWN to decide the outcome with that
value (it may have had it, masked), and a None means the direction is not
known from the records. The page never says "was never true" — the records
cannot establish that.
"""

from __future__ import annotations

import pytest

from ectt.cov.justification import AnnotatedCoverage
from ectt.cov.mcdc import (
    ConditionStatus,
    DecisionCoverage,
    McdcResult,
    UnmeasuredDecision,
)
from ectt.exh.results import finalize_result
from ectt.rep.errors import ReportModelError
from ectt.rep.html import render_html
from ectt.rep.model import CoverageEntry, ReportModel, build_report_model
from tests.rep.test_renderers import CLOCK, _result_set

_UNIT = "src/mcdc_sample.c"


def _model() -> ReportModel:
    return build_report_model(
        _result_set((finalize_result("t.a", "pass", "ab" * 32),)),
        coverage=(CoverageEntry(unit=_UNIT, covered=8, total=10),),
        clock=CLOCK,
    )


def _measured(**overrides: object) -> McdcResult:
    """A measured result with a named decision, an unnamed record and a skip."""
    values: dict = {
        "status": "measured",
        "reason": None,
        "compiler_version": "14.4.0",
        "max_conditions": 64,
        "decisions_known": True,
        "decisions": (
            DecisionCoverage(
                file=_UNIT,
                function="and2",
                line=2,
                expression="a && b",
                conditions=(
                    ConditionStatus(index=0, expression="a", seen_true=True, seen_false=True),
                    ConditionStatus(index=1, expression="b", seen_true=True, seen_false=False),
                ),
                covered=3,
            ),
            DecisionCoverage(
                file=_UNIT,
                function="unnamed",
                line=9,
                expression=None,
                conditions=(ConditionStatus(index=0, expression=None, seen_true=None, seen_false=None),),
                covered=1,
            ),
        ),
        "unmeasured": (
            UnmeasuredDecision(
                function="constant",
                line=8,
                expression="0",
                conditions=0,
                reason="constant_decision",
                detail="every condition is constant; GCC records nothing",
            ),
        ),
    }
    values.update(overrides)
    return McdcResult(file=_UNIT, **values)


def _render(mcdc: McdcResult | None) -> str:
    return render_html(_model(), AnnotatedCoverage(files=()), {}, mcdc=mcdc)


def test_the_mcdc_section_states_form_mechanism_and_per_condition_detail() -> None:
    """verifies: TOOL-REP-050, TOOL-COV-060 — detail, form and mechanism, on the page."""
    page = _render(_measured())
    assert "<h2>MC/DC</h2>" in page
    assert "form: masking" in page and "mechanism: gcc -fcondition-coverage" in page
    assert "compiler: 14.4.0" in page
    assert "measured outcomes: 4/6" in page
    # directions use the fixed wording; the escaped expression is shown as written
    assert "<td>a</td><td>shown</td><td>shown</td></tr>" in page
    assert "<td>b</td><td>shown</td><td>not shown</td></tr>" in page
    assert "<td>condition 0</td><td>unknown</td><td>unknown</td></tr>" in page
    assert "a &amp;&amp; b" in page
    # a decision the compiler recorded nothing for is named with its reason
    assert "Decisions with no record" in page
    assert "constant:8" in page and "constant_decision" in page


def test_a_direction_is_never_worded_as_never() -> None:
    """verifies: TOOL-COV-070 — False is "not shown"; the page never says "never"."""
    assert "never" not in _render(_measured()).lower()


def test_an_unmeasured_result_states_its_reason() -> None:
    """An unmeasured result is stated, never silently dropped or filled."""
    page = _render(_measured(status="unmeasured", reason="mcdc_not_available", decisions=(), unmeasured=()))
    assert "MC/DC unmeasured: mcdc_not_available" in page
    assert "measured outcomes" not in page
    assert "form: masking" in page


def test_without_mcdc_the_page_has_no_section() -> None:
    """Without an McdcResult the page is byte-identical to the section-less report."""
    assert "<h2>MC/DC</h2>" not in _render(None)


def test_the_page_is_byte_stable() -> None:
    assert _render(_measured()) == _render(_measured())


def test_a_nul_in_an_expression_is_refused() -> None:
    """Error case: what an HTML page cannot carry is refused by name."""
    broken = _measured(
        decisions=(
            DecisionCoverage(
                file=_UNIT,
                function="and2",
                line=2,
                expression="a\x00b",
                conditions=(ConditionStatus(index=0, expression="a\x00b", seen_true=True, seen_false=True),),
                covered=2,
            ),
        )
    )
    with pytest.raises(ReportModelError) as refused:
        _render(broken)
    assert refused.value.reason == "html_illegal_character"


def test_a_lone_surrogate_in_an_expression_is_refused() -> None:
    broken = _measured(
        decisions=(
            DecisionCoverage(
                file=_UNIT,
                function="and2",
                line=2,
                expression="a\udcffb",
                conditions=(ConditionStatus(index=0, expression="a\udcffb", seen_true=True, seen_false=True),),
                covered=2,
            ),
        )
    )
    with pytest.raises(ReportModelError) as refused:
        _render(broken)
    assert refused.value.reason == "unencodable_text"

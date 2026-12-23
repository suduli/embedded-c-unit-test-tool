# implements: TOOL-COV-060, TOOL-REP-050
"""The per-decision MC/DC detail in the plain-text and PDF reports (issue #388)."""

from __future__ import annotations

from ectt.cov.mcdc import UnmeasuredDecision
from ectt.rep.pdf import render_pdf
from ectt.rep.render import render_text
from tests.rep.test_html_mcdc import _measured
from tests.rep.test_mcdc_statement import _model


def test_every_decision_and_condition_is_listed() -> None:
    result = _measured()
    text = render_text(_model(), mcdc=result)
    lines = text.splitlines()
    assert f"mcdc outcomes: {result.covered}/{result.total}; " in text
    assert "  decision and2:2: 3/4 outcomes shown: a && b" in lines
    assert "    condition 1: true=shown, false=not shown: b" in lines
    for skipped in result.unmeasured:
        assert f"  decision {skipped.function}:{skipped.line} not recorded: {skipped.reason}" in text
    assert b"    condition 1: true=shown, false=not shown: b" in render_pdf(_model(), mcdc=result)


def test_an_unmeasured_result_gives_its_reason() -> None:
    result = _measured(status="unmeasured", reason="no condition coverage", decisions=(), unmeasured=())
    assert "mcdc unmeasured: no condition coverage" in render_text(_model(), mcdc=result)
    assert b"mcdc unmeasured: no condition coverage" in render_pdf(_model(), mcdc=result)


def test_source_text_spread_over_lines_stays_on_one_line() -> None:
    skipped = UnmeasuredDecision("f", 7, "a &&\n\tb", 2, "no_condition_record", "none")
    text = render_text(_model(), mcdc=_measured(decisions=(), unmeasured=(skipped,)))
    assert "  decision f:7 not recorded: no_condition_record: a && b" in text.splitlines()
    assert "    none" in text.splitlines()

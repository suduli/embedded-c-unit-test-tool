"""Issue #483: distinguish execution metrics from MC/DC independence evidence."""

from dataclasses import replace

from ectt.cov.justification import AnnotatedCoverage, AnnotatedFile, AnnotatedLine
from ectt.cov.model import MetricTotals
from ectt.rep.html import render_html
from tests.rep.test_html_mcdc import _UNIT, _measured, _model


def test_metric_rows_are_labeled_and_have_percentages_without_false_full_coverage():
    page = render_html(
        _model(), AnnotatedCoverage(files=()), {},
        coverage_metrics={_UNIT: {
            "lines": MetricTotals(11, 11),
            "branches": MetricTotals(6, 6),
            "functions": MetricTotals(2, 2),
        }},
        mcdc=_measured(),
    )
    assert "<th>metric</th>" in page
    assert "Lines" in page and "Branches" in page and "Functions" in page
    assert "MC/DC outcomes" in page
    assert "100.0%" in page and "66.7%" in page
    assert "8</td><td>10" not in page  # generic figures cannot masquerade as lines


def test_zero_or_unavailable_metric_is_not_applicable_not_full():
    page = render_html(_model(), AnnotatedCoverage(files=()), {}, coverage_metrics={
        _UNIT: {"lines": MetricTotals(0, 0), "branches": MetricTotals(0, None)},
    })
    assert "Not applicable" in page
    assert "100.0%" not in page


def test_coverage_only_report_explains_absent_tests_and_run_completeness():
    page = render_html(replace(_model(), tests=()), AnnotatedCoverage(files=()), {})
    assert "No test results were supplied" in page
    assert "<h2>Tests</h2>" not in page
    assert "<h2>Summary</h2>" not in page
    assert "Run completeness" in page
    assert "coverage completeness" in page
    assert 'name="viewport"' in page
    assert "prefers-color-scheme:dark" in page


def test_line_execution_and_incomplete_mcdc_are_independent_indicators():
    annotated = AnnotatedCoverage(files=(AnnotatedFile(_UNIT, (
        AnnotatedLine(2, 4, "covered"), AnnotatedLine(9, 1, "covered"),
    ), ()),))
    page = render_html(_model(), annotated, {_UNIT: "int f(void) {\n return 1;\n}"}, mcdc=_measured())
    assert '<span class="covered"' in page
    assert 'data-mcdc="incomplete"' in page
    assert "MC/DC incomplete: 3/4" in page
    assert "independently deciding" in page
    assert "never true" not in page


def test_mcdc_indicator_does_not_attach_to_another_file_at_the_same_line():
    annotated = AnnotatedCoverage(files=(AnnotatedFile("other.c", (AnnotatedLine(2, 1, "covered"),), ()),))
    page = render_html(_model(), annotated, {"other.c": "int f;\nint g;"}, mcdc=_measured())
    assert 'data-mcdc="incomplete"' not in page


def test_record_completeness_is_not_claimed_as_full_outcome_coverage():
    page = render_html(_model(), AnnotatedCoverage(files=()), {}, mcdc=_measured(unmeasured=()))
    assert "decision inventory complete" in page
    assert "outcome coverage incomplete" in page


def test_no_gcov_data_uses_an_explicit_empty_state():
    page = render_html(replace(_model(), tests=()), AnnotatedCoverage(files=()), {}, coverage_metrics={})
    assert "No coverage evidence was supplied" in page
    coverage_section = page.split("<h2>Coverage</h2>")[1].split("<h2>Annotated source</h2>")[0]
    assert "<table" not in coverage_section


def test_mcdc_notes_sum_same_line_decisions_once_and_explain_missing_records():
    result = _measured()
    repeated = replace(result.decisions[0], covered=2)
    annotated = AnnotatedCoverage(files=(AnnotatedFile(_UNIT, (
        AnnotatedLine(2, 4, "covered"), AnnotatedLine(8, 1, "covered"),
    ), ()),))
    page = render_html(_model(), annotated, {_UNIT: "\n" * 9},
                       mcdc=replace(result, decisions=(*result.decisions, repeated),
                                    unmeasured=(replace(result.unmeasured[0], reason="no_condition_record"),)))
    assert "MC/DC incomplete: 5/8" in page
    assert 'data-mcdc="unmeasured"' in page

# implements: TOOL-COV-010, TOOL-COV-020, TOOL-COV-110, TOOL-COV-130, TOOL-COV-220
"""End-to-end coverage check on real GCC 14.4.0 output (tests/cov/fixtures/gcc14/).

The reader, the merge, the metrics and the thresholds are checked against
HAND-COUNTED results for ``mcdc.c`` — counted from the source and the calls
its ``main`` makes, not from the fixture:

- statements: 17 line records (lines 2-18; the ``#define`` and main's closing
  brace carry no code, so GCC records nothing for them), 16 covered (``unused``
  is never called). ``constant``'s ``if (0)`` folds out entirely.
- branches: 30 arcs — the four-arc shape of a two-operand ``&&``, the six-arc
  shape of ``a && (b || c)``, the eight-arc shape of the two-arm ``repeated``,
  four arcs each for ``side`` and ``macro``, four never-taken arcs for the
  uncalled ``unused``; 14 covered (mcdc.c never calls ``and2(1,0)``, never
  calls ``nested(1,1,*)`` or ``nested(1,0,0)``, calls ``repeated(1,1)`` only,
  and ``bump()`` cannot return false).
- functions: 9, of which 8 ran (``unused`` did not).
- calls: 10 call sites on executed lines, all returned.

A capture without ``-b`` (``shapes``, ``lines``) carries no branch records:
branch coverage is not applicable there, and a configured branch threshold
must fail as ``no_data`` unless the caller allows it.

What cannot be checked yet (needs the gcc:14 container, see
docs/glm-night/overnight-20261127/SECOND_PASS_B.md): a program spanning two
files with a shared header, and -O2 output.
"""

from __future__ import annotations

from fractions import Fraction
from pathlib import Path

import pytest

from ectt.cov.gcov import read_gcov_document
from ectt.cov.merge import RunAdmission, RunCoverage, merge_run_coverage
from ectt.cov.metrics import document_metrics
from ectt.cov.thresholds import MetricThreshold, enforce_thresholds

FIXTURES = Path(__file__).parent / "fixtures" / "gcc14"


def _document(name: str):
    return read_gcov_document((FIXTURES / f"{name}.gcov.json").read_bytes())


def test_reader_metrics_and_thresholds_agree_with_the_hand_count() -> None:
    """verifies: TOOL-COV-010, TOOL-COV-020, TOOL-COV-130 — real output, hand-counted."""
    metrics = document_metrics(_document("mcdc"))
    assert (metrics["statements"].covered, metrics["statements"].total) == (16, 17)
    assert (metrics["branches"].covered, metrics["branches"].total) == (14, 30)
    assert (metrics["functions"].covered, metrics["functions"].total) == (8, 9)
    assert (metrics["calls"].covered, metrics["calls"].total) == (10, 10)

    result = enforce_thresholds(
        metrics,
        [
            MetricThreshold("statements", Fraction(15, 17)),
            MetricThreshold("branches", Fraction(7, 15)),
        ],
    )
    assert result.passed
    assert [(e.metric, e.state) for e in result.evaluations] == [
        ("statements", "pass"),
        ("branches", "pass"),
    ]

    failed = enforce_thresholds(metrics, [MetricThreshold("branches", Fraction(1, 1))])
    assert not failed.passed
    assert [(e.metric, e.state, e.covered, e.total) for e in failed.evaluations] == [
        ("branches", "fail", 14, 30)
    ]


def test_a_capture_without_branch_records_has_no_applicable_branch_total() -> None:
    """verifies: TOOL-COV-020 — no fabricated 100% when no branch was measured."""
    metrics = document_metrics(_document("shapes"))
    assert metrics["branches"].total is None
    assert metrics["statements"].total > 0

    failed = enforce_thresholds(metrics, [MetricThreshold("branches", Fraction(1, 1))])
    assert not failed.passed
    assert [(e.metric, e.state, e.total) for e in failed.evaluations] == [("branches", "no_data", None)]

    allowed = enforce_thresholds(
        metrics, [MetricThreshold("branches", Fraction(1, 1))], allow_not_applicable=("branches",)
    )
    assert allowed.passed
    assert allowed.evaluations[0].state == "not_applicable"


def test_merging_two_runs_of_real_output_never_invents_coverage() -> None:
    """verifies: TOOL-COV-110 — counts sum, covered outcomes do not."""
    document = _document("mcdc")
    merged = merge_run_coverage(
        [
            RunCoverage(test_id="run-1", outcome="pass", completeness="complete", document=document),
            RunCoverage(test_id="run-2", outcome="pass", completeness="complete", document=document),
        ]
    )
    once = document_metrics(document)
    twice = document_metrics(merged.document)
    # statement lines and branch arcs keep their covered/total shape: counts
    # double, but a line or an arc either ran or did not
    assert (twice["statements"].covered, twice["statements"].total) == (16, 17)
    assert (twice["branches"].covered, twice["branches"].total) == (14, 30)
    assert (once["statements"].total, once["branches"].total) == (17, 30)
    # the line counts themselves did double
    (file,) = [f for f in merged.document.files if f.file.endswith("mcdc.c")]
    (and2,) = [line for line in file.lines if line.line_number == 2]
    assert and2.count == 4


def test_a_crashed_run_is_quarantined_out_of_the_aggregate() -> None:
    """verifies: TOOL-COV-220 — a run recorded as crashed never feeds the aggregate."""
    good = _document("mcdc")
    other = _document("shapes")
    merged = merge_run_coverage(
        [
            RunCoverage(test_id="run-1", outcome="pass", completeness="complete", document=good),
            RunCoverage(test_id="crash-1", outcome="error", completeness="complete", document=other),
        ]
    )
    assert [(e.test_id, e.reason) for e in merged.excluded] == [("crash-1", "quarantined_outcome")]
    assert {f.file for f in merged.document.files} == {f.file for f in good.files} == {"mcdc.c"}
    metrics = document_metrics(merged.document)
    assert (metrics["statements"].covered, metrics["statements"].total) == (16, 17)

    admitted = merge_run_coverage(
        [
            RunCoverage(test_id="run-1", outcome="pass", completeness="complete", document=good),
            RunCoverage(test_id="crash-1", outcome="error", completeness="complete", document=other),
        ],
        admissions={
            "crash-1": RunAdmission(test_id="crash-1", admitted=True, reason="owner reviewed the crash")
        },
    )
    assert admitted.excluded == ()
    assert any(f.file.endswith("shapes.c") for f in admitted.document.files)


@pytest.mark.parametrize(
    ("overrides",),
    [
        ({"completeness": "truncated", "advisory": "gcov run interrupted"},),
        ({"completeness": "missing", "document": None, "advisory": "artifact lost"},),
    ],
)
def test_an_incomplete_artifact_is_excluded_with_its_advisory(overrides: dict) -> None:
    """verifies: TOOL-COV-180 — a truncated or missing artifact never aggregates."""
    document = _document("mcdc")
    values: dict = {"test_id": "run-2", "outcome": "pass", "completeness": "complete", "document": document}
    values.update(overrides)
    runs = [
        RunCoverage(test_id="run-1", outcome="pass", completeness="complete", document=document),
        RunCoverage(**values),
    ]
    merged = merge_run_coverage(runs)
    assert [(e.test_id, e.reason) for e in merged.excluded] == [("run-2", "incomplete_artifact")]
    assert merged.excluded[0].advisory == overrides["advisory"]

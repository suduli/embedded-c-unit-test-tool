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

Two files sharing a header (``tests/cov/fixtures/gcc14-two-file/``; see its
README). The -O0 numbers were HAND-COUNTED from ``main.c``, ``twice.c`` and
``shared.h`` before the capture was taken. The program runs once; ``main``
calls ``clamp(-5)`` and ``twice(30)``, which calls ``clamp(60)``, and never
calls ``never`` (``argc`` is 1).

statements (lines that carry code; GCC gives none to closing braces):

- ``shared.h`` lines 4-9: 6, of which 8 (``return 100``) never runs: 5 of 6.
  Neither translation unit alone reaches 5: ``main.o``'s copy of ``clamp``
  runs 4, 5, 6 and ``twice.o``'s runs 4, 5, 7, 9.
- ``twice.c`` lines 2, 3: 2 of 2.
- ``main.c`` lines 2, 3 (``never``, not run), 5-12: 10, of which 2, 3, 9 and 12
  do not run: 6 of 10.

branches: ``shared.h`` both arcs of ``v < 0`` and one of ``v > 100`` (3 of 4);
``main.c`` one arc of each of its two ``if`` statements (2 of 4).

functions: ``clamp``, ``twice``, ``main`` run, ``never`` does not (3 of 4).

calls: ``twice.c`` line 3; ``main.c`` lines 3 (never run), 6, 7 and 9 (never
run): 3 of 5.

The -O2 figures are what GCC 14.4.0 recorded, NOT hand counts: the optimiser
removes functions, lines and arcs, so they do not measure the source. For
``mcdc.c`` only ``main`` is left and every metric that exists reads 100 %,
although ``unused`` is never called; ``shapes.c`` goes the other way, because
its calls are removed while the functions stay.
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
TWO_FILE = FIXTURES.parent / "gcc14-two-file"

OBSERVED_O2: dict[str, dict[str, tuple[int, int | None]]] = {
    "two-file": {"statements": (9, 10), "branches": (2, 4), "functions": (2, 2), "calls": (1, 1)},
    "mcdc": {"statements": (1, 1), "branches": (0, None), "functions": (1, 1), "calls": (0, None)},
    "shapes": {"statements": (1, 19), "branches": (0, None), "functions": (1, 16), "calls": (0, None)},
}


def _document(name: str):
    return read_gcov_document((FIXTURES / f"{name}.gcov.json").read_bytes())


def _read(path: Path):
    return read_gcov_document(path.read_bytes())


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


def _merged(folder: Path):
    return merge_run_coverage(
        [
            RunCoverage(
                test_id=unit,
                outcome="pass",
                completeness="complete",
                document=_read(folder / f"{unit}.gcov.json"),
            )
            for unit in ("main", "twice")
        ]
    ).document


def _totals(document, *names: str) -> dict[str, tuple[int, int | None]]:
    metrics = document_metrics(document)
    return {name: (metrics[name].covered, metrics[name].total) for name in names}


def _file(document, name: str):
    (found,) = [f for f in document.files if f.file == name]
    return found


def test_a_shared_header_is_attributed_to_both_translation_units() -> None:
    """verifies: TOOL-COV-110 - each object records its own view of the header."""
    seen = {}
    for unit in ("main", "twice"):
        header = _file(_read(TWO_FILE / f"{unit}.gcov.json"), "shared.h")
        seen[unit] = sorted(line.line_number for line in header.lines if line.count > 0)
    assert seen == {"main": [4, 5, 6], "twice": [4, 5, 7, 9]}


def test_the_merged_header_counts_each_line_once_and_matches_the_hand_count() -> None:
    """verifies: TOOL-COV-010, TOOL-COV-020, TOOL-COV-110."""
    document = _merged(TWO_FILE)
    assert sorted(f.file for f in document.files) == ["main.c", "shared.h", "twice.c"]
    header = _file(document, "shared.h")
    assert [(line.line_number, line.count) for line in header.lines] == [
        (4, 2), (5, 2), (6, 1), (7, 1), (8, 0), (9, 1)
    ]
    assert _totals(document, "statements", "branches", "functions", "calls") == {
        "statements": (13, 18),
        "branches": (5, 8),
        "functions": (3, 4),
        "calls": (3, 5),
    }


def test_at_o2_the_two_file_program_still_reads_and_merges() -> None:
    """verifies: TOOL-COV-110 - observed -O2 figures, not hand counts."""
    document = _merged(TWO_FILE / "O2")
    assert _totals(document, "statements", "branches", "functions", "calls") == OBSERVED_O2["two-file"]


@pytest.mark.parametrize("name", ["mcdc", "shapes"])
def test_o2_output_of_the_end_to_end_programs_reads(name: str) -> None:
    """verifies: TOOL-COV-010 - observed -O2 figures, not hand counts."""
    folder = FIXTURES.parent / ("gcc14-corpus/O2" if name == "mcdc" else "gcc14-two-file/O2")
    document = _read(folder / f"{name}.gcov.json")
    assert _totals(document, "statements", "branches", "functions", "calls") == OBSERVED_O2[name]

<!--
SPDX-License-Identifier: Apache-2.0
-->

# DRAFT: Coverage — reading, merging, thresholds

> **Status: DRAFT** - authored by the lane B run of 2026-11-29. This page
> describes only what exists in the code today; anything planned is marked
> **not yet available**. The final wording is the owner's decision. This page
> is not in the documentation index yet; adding it there is the owner's call.

Coverage in ectt is measured from GCC's gcov JSON output and processed
entirely offline. There is no compiler on the machine that runs ectt unless
you install one; the coverage data always comes from a build you made.

## Reading gcov output

`ectt.cov.gcov.read_gcov_document` parses the gcov JSON intermediate format
(format versions 1 and 2, gzip-compressed or plain) into the coverage model.
Every deviation from the documented format is refused with a named error
before any figure is derived: an unknown format version, a condition record
whose `covered` exceeds its `count`, a duplicated line or function. GCC 14's
condition records (`gcc -fcondition-coverage`) are part of the same document.

## Metrics

`ectt.cov.metrics` derives statement, branch, function and call coverage as
exact fractions - never floats, so a threshold boundary cannot shift by
rounding. A metric with no data reports an empty total rather than a
fabricated 100% (a file captured without `-b` has no applicable branch
coverage).

## Merging runs

`ectt.cov.merge.merge_run_coverage` merges per-test coverage into one
aggregate with per-run provenance. A run recorded as crashed or timed out is
quarantined: its artifact stays visible in the provenance but never feeds
the aggregate unless a recorded admission decision explicitly admits it. An
incomplete artifact (truncated or missing) is always excluded, with its
advisory attached. Counts sum; a condition outcome is shown in the merge
only when it was shown in every contributing run - merging never invents
coverage.

## Thresholds

`ectt.cov.thresholds.enforce_thresholds` evaluates configured minimums
against the measured totals. Minimums are exact fractions. A metric with no
measured data records `no_data` and FAILS the run, because an empty or
broken coverage run must not pass a required threshold - unless the caller
names it in `allow_not_applicable`, which records `not_applicable` and does
not fail.

Projects configure thresholds in an optional `coverage_thresholds` section
(`ectt.prj.thresholds.coverage_thresholds_from_data`): metric minimums as
exact fraction strings (`4/5` or `9/10`) plus the `allow_not_applicable`
list. Floats are refused in the file and in memory. The metrics available
today are `statements`, `branches` and `mcdc` (MC/DC, see the MC/DC page);
projects written before a metric existed keep loading unchanged.

## MC/DC

`ectt.cov.mcdc.measure_mcdc` reads GCC's condition records and reports, per
decision, which conditions were shown to decide the outcome and with which
value, in the masking form GCC implements. Every unmeasured decision is
named with its reason. A configured `mcdc` minimum fails the run when MC/DC
is unavailable or unmeasured - missing MC/DC data never silently passes.
See the MC/DC page for the form, the wording of a condition's directions,
and what is not claimed.

## What is measured, and where from

Measure at `-O0`: at -O2 the condition records stop describing the source
decisions (value decisions lose their records; surviving records merge and
match no source decision). The findings and the open owner options are in
`docs/proposals/mcdc-O2-DRAFT.md`. The tool's own build plan compiles -O0.

## Not yet available

- CLI operations for coverage. The engine surface is the Python API;
  `ectt.cli.coverage_run` exists in code but is not wired into the CLI
  catalogue, whose only operation today is `operation.cancel`.
- A certification-report consumer guide (the certification report exists and
  carries coverage; this page does not walk its JSON).

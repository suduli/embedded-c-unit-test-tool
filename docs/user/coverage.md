<!--
SPDX-License-Identifier: Apache-2.0
-->

# DRAFT: Coverage — reading, merging, thresholds

> **Status: DRAFT** - authored by the lane B run of 2026-11-29. This page
> describes only what exists in the code today; anything planned is marked
> **not yet available**. The final wording is the owner's decision. This page
> is not in the documentation index yet; adding it there is the owner's call.

Coverage in ectt is measured from GCC's gcov JSON output and processed
entirely offline. Install GCC and its matching gcov on PATH to collect new
coverage with the host build command, or supply existing captured evidence.

## Collecting coverage from a host run

Add `--coverage` to an existing `build-run` invocation:

```powershell
python -m ectt.cli build-run --root . --unit src/calc.c --harness build/ectt/host/generated/calc --output build/ectt/host/results/calc --coverage
```

Use the actual generated harness directory for your project. Keep any existing
`--test-cases`, `--sources` and `--cflags` arguments. The command builds in a fresh
private directory, executes the tests, invokes gcov with JSON and branch output,
and writes `ectt-coverage.gcov.json` beside `results.json`. When this output is
inside the environment's `<output_root>/<environment>/results/` directory,
the Tree and Coverage tabs discover it on refresh. No copying is needed.
The Tree Run action also requests coverage when its host GCC environment's
coverage setting is enabled.

GCC and gcov must report the same version. GCC 14+ adds condition instrumentation;
older GCC retains line and branch coverage with `mcdc_not_available`. The JSON
command response states the tool versions, MC/DC availability and collection
status. The exit code keeps the test outcome: 10 for a failed, crashed or timed-out
test, 1 for a build failure. When every test passed but coverage could not be
collected, the status is `error` and the exit code is 1. A crashed, timed-out or
incomplete run publishes no coverage; its status is `not_published`. Coverage support does not change the existing compiler's timeout policy;
the new probe and gcov subprocesses each have a 30-second timeout.

Every new invocation in the same output folder removes only this producer's
previous `ectt-coverage.gcov.json`, including a new run without `--coverage`.
Other imported documents are preserved. A full run and a selected-test run in
different output folders remain separate evidence; the tree merges current
documents across the environment using the existing conservative merge rules.
Coverage collected by a run that a newer full run replaced is not counted.
Documents you copied in yourself always count. Where two documents were
instrumented differently, line counts are still added up, but branch and
condition figures are dropped for that unit and the tree lists a problem.
In a project whose output path has non-ASCII characters the build runs in the
system temporary folder, because GCC's coverage runtime on Windows cannot write
to such a path.
If neither the output folder nor the temporary folder has an ASCII-only path, coverage
is refused with that reason and the tests still run.

`coverage-run --gcov capture.gcov.json --html report.html` remains an evidence-only
operation: it plans flags and renders supplied JSON/gzip evidence without
executing a compiler. Its report now labels lines, branches, functions and
MC/DC outcomes separately, with raw totals and one-decimal percentages.
The tree retains line filters and displays additional branch/function totals;
parents sum counters rather than averaging percentages. Missing metrics are
shown as no data/not applicable, not full coverage.

An executed source line can have incomplete MC/DC. The HTML source view keeps
its line-execution status and adds a separate MC/DC indicator. "Not shown"
means independence was not demonstrated; it does not establish that a condition
did not take that value. The report's `partial` flag concerns the test run's
completeness and says nothing about coverage completeness.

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

- A certification-report consumer guide (the certification report exists and
  carries coverage; this page does not walk its JSON).

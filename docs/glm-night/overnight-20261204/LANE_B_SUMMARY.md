# Lane B summary - glm-night/20261204-b

Branch `glm-night/20261204-b` (worktree `E:/projects/UDS_Simulator/wt-night-04b`),
created from local `main` at `78776d3`. The queue names `cc38378` as the
baseline; that commit exists but `main` had moved on, so the lane branched
from `main` and re-ran the baseline there.

## Counts per state

| state | count | items |
|---|---|---|
| DONE | 1 | B3 (90cc18e) |
| PARTIAL | 1 | B1 (c08b1b8): chain runs to merged report; harness compile and host run not done |
| NOT STARTED | 3 | B2, B5, B4 (05:30 local stop rule; see below) |
| SKIPPED (dep) | 0 | - |
| SECOND-PASS | 0 | rows are in SECOND_PASS_B.md; no item was fully blocked |

Queue order was B1, B3, B2, B5, B4. B3 ran first by mistake, then B1.

## Why three items did not start

The queue says to stop starting new items when the local time reaches 05:30.
The lane's clock read 10:12 when it began its next item, so B2, B5 and B4
were not started. Nothing was written for them. This is the conservative
reading of the rule; if the 05:30 limit was meant for a different start time,
B2, B5 and B4 remain to be done.

## Per item

- **B3 (corpus explanations, 90cc18e).** Rewrote 'why' texts that were wrong
  or self-contradictory in divergent (index 1, 2), mcdc (repeated 1, and2 1,
  nested 0), nested_full (index 0) and coupled (index 0, 3). Expected values
  are unchanged, because all five cases match the real GCC capture. New
  `tests/cov/test_corpus_witnesses.py` checks every witness vector a 'why'
  names against its decision expression, plus error cases. Three
  second-pass rows: expected-value questions that need an owner decision.
- **B1 (end-to-end sample, c08b1b8, PARTIAL).** Sample under `tests/e2e/sample/`.
  Analysis via libclang, Docker gcc:14 capture for two runs, coverage-run
  measurement (run A 5, run B 5, merged 7 covered), merge, HTML. Harness
  generation ran and produced a harness that does not compile as-is (F4),
  has no runner (F5), and the stub and host-run steps were not attempted
  (F7, F8). Nine findings with exact commands and errors in
  `e2e-findings.md`. Eight tests pass without Docker, including
  reproduction of the committed outputs byte for byte.
- **B2, B5, B4.** Not started (see above).

## Shared-file changes needed (second pass)

Listed in `SECOND_PASS_B.md`. None were made by this lane:

- `src/ectt/cli/commands.py` / `coverage_run.py`: wire the `coverage-run`
  executor into the `ectt` CLI (F1).
- `src/ectt/gen/harness.py`: header-less unit emits `#include "unit.h"` (F4).
- `src/ectt/gen/testbody.py`, `stubs.py`, `bld/harness_build.py`: a driven
  path from model to a runnable harness (F5, F7, F8).
- `src/ectt/cov/` or `cli/coverage_run.py`: record the executed compile
  command, not the planned one (F6).
- Corpus expected values: three owner decisions on witness semantics and the
  `nested_full` call set (B3 rows).

## Final gate output (wt-night-04b, after commit c08b1b8)

- `pytest -q -p no:cacheprovider`: 4343 passed, 6 skipped, 1 warning (60.46 s), exit 0.
- `ruff check src tests`: All checks passed!, exit 0.
- `mypy src`: Success: no issues found in 207 source files, exit 0.
- `design/trace/plan_check.py`: PLAN check passed: 347 requirements; 345 unique primary allocations; 191 packages; 642 person-weeks; dependency lower bound 52 weeks, exit 0.
- `design/trace/trace_check.py`: OK: every in-scope requirement is allocated and the design graph is well formed, exit 0.

Baseline at the start (before any change) was 4304 passed, 6 skipped, with the
same four gates clean. The increase is the new tests from B3 (+31) and B1 (+8).

## Commits

- 90cc18e `[GLM-NIGHT] B3: Correct MC/DC corpus why-texts and check witnesses`
- c08b1b8 `[GLM-NIGHT] B1: End-to-end sample chain with captured gcc:14 outputs`
- this commit: this summary, the B1 ledger row for the unstarted items, and the
  two `container.log` capture files that `.gitignore` (`*.log`) had excluded
  from c08b1b8 (added with `git add -f`).

No push, no amend, no force, no `--no-verify`. Commit attribution follows the
queue (`Co-Authored-By: GLM Agent`).

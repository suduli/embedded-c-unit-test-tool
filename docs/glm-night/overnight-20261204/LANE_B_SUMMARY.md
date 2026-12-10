# Lane B summary - glm-night/20261204-b

Branch `glm-night/20261204-b` (worktree `E:/projects/UDS_Simulator/wt-night-04b`),
created from local `main` at `78776d3`. The queue names `cc38378` as the
baseline; that commit exists but `main` had moved on, so the lane branched from
`main` and re-ran the baseline there (4304 passed, 6 skipped).

## Counts per state

| state | count | items |
|---|---|---|
| DONE | 4 | B3 (90cc18e), B2 (89ab5b5), B5 (b7cd86f), B4 (2284e97) |
| PARTIAL | 1 | B1 (c08b1b8): chain runs to a merged report; harness compile and host run not done |
| SKIPPED (dep) | 0 | - |
| SECOND-PASS | 0 | rows in SECOND_PASS_B.md; no item was fully blocked |

Queue order was B1, B3, B2, B5, B4. B3 ran first by mistake, then B1.

## The 05:30 stop rule

The first pass stopped at the 05:30 local stop rule and did not start B2, B5
and B4. On your instruction to continue, the lane finished them after 12:26
local time. The later commits are the record of that decision.

## Per item

- **B3 (corpus explanations, 90cc18e).** Rewrote wrong or self-contradictory
  'why' texts in five MC/DC corpus files. Expected values unchanged: all five
  cases match the real GCC capture. New `tests/cov/test_corpus_witnesses.py`
  checks every named witness vector against its decision (plus error cases).
  Three second-pass rows for expected-value questions.
- **B1 (end-to-end sample, c08b1b8, PARTIAL).** Sample under `tests/e2e/sample/`.
  libclang analysis, Docker gcc:14 capture for two runs, coverage-run
  measurement (run A 5, run B 5, merged 7 covered), merge, HTML. Harness
  generation ran and produced a harness that does not compile as-is (F4), has
  no runner (F5); stub and host-run steps not attempted (F7, F8). Nine findings
  with exact commands and errors in `e2e-findings.md`. 8 tests pass without
  Docker; the chain reproduces committed outputs byte for byte.
- **B2 (modified-copy report marker, 89ab5b5).** Optional `modified_copies`
  record on the report model: digest-bound JSON and an HTML section "Modified
  copy tested". Reports without it are byte-unchanged. rep does not import gen.
  Caller wiring is a second-pass row. 6 tests.
- **B5 (hostile result streams, b7cd86f).** Tests only: 400 seeded random
  streams plus 13 hand-written hostile streams. Invariant: a pass is reported
  only when the stream supports it. One real defect pinned as a strict xfail
  (superscript digit gives ValueError, not a named error); verified it fails
  for that reason with the marker removed. Fix is in `src/ectt/exh/runner.py`,
  outside this lane's paths.
- **B4 (user page, 2284e97).** `docs/user/generation.md` (DRAFT). Every example
  was run; `tests/core/test_generation_page.py` runs them again. Dropped an
  unverified claim from the older harness page about parsing C without a
  compiler.

## Shared-file changes needed (second pass)

Listed in `SECOND_PASS_B.md`. None made by this lane outside its own paths:

- `src/ectt/cli/commands.py` / `coverage_run.py`: wire the `coverage-run`
  executor into the `ectt` CLI (B1 F1).
- `src/ectt/gen/harness.py`: header-less unit emits `#include "unit.h"` (B1 F4).
- `src/ectt/gen/testbody.py`, `stubs.py`, `bld/harness_build.py`: driven path
  from model to runnable harness (B1 F5, F7, F8).
- `src/ectt/cov/` or `cli/coverage_run.py`: record the executed compile command
  (B1 F6).
- `src/ectt/gen/callwrap.py` caller and report build call sites: pass the copy
  record into reports (B2).
- `src/ectt/exh/runner.py`: non-ASCII digit in a FAILURE line (B5).
- Corpus expected values: owner decisions on witness semantics and the
  `nested_full` call set (B3).

## Final gate output (wt-night-04b, at 2284e97)

- `pytest -q -p no:cacheprovider`: 4769 passed, 6 skipped, 1 xfailed, 1 warning (66.30 s), exit 0.
- `ruff check src tests`: exit 0.
- `mypy src`: Success: no issues found in 207 source files, exit 0.
- `design/trace/plan_check.py`: exit 0.
- `design/trace/trace_check.py`: exit 0.

Attribution on commits follows the queue (`Co-Authored-By: GLM Agent`). No push,
no amend, no force, no `--no-verify`.

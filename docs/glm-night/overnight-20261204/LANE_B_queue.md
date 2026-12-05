# Overnight GLM queue, lane B (generated; do not edit, regenerate)

You are an unattended executor on the ZAI harness. No human will answer. For any ambiguity, take the most conservative reading, write the assumption in the ledger, continue.

## Setup (once)
```
cd /e/projects/UDS_Simulator/Unit
git worktree add ../wt-night-04b -b glm-night/20261204-b main
cd ../wt-night-04b
python -m venv .venv
.venv/Scripts/python.exe -m pip install -e ".[dev]"
```
Baseline at the branch point (local `main` cc38378): 4304 passed, 6 skipped; ruff, mypy, plan_check, trace_check all clean. Create `docs/glm-night/overnight-20261204/LANE_B_LEDGER.md` with header `| item | state | commit | est tokens | cumulative | notes |` if missing, and `docs/glm-night/overnight-20261204/SECOND_PASS_B.md` with header `| item | what is needed | why it needs a human | where |`.

## Gate block (run before every commit; all must exit 0)
```
.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider
.venv/Scripts/python.exe -m ruff check src tests
.venv/Scripts/python.exe -m mypy src
.venv/Scripts/python.exe design/trace/plan_check.py
.venv/Scripts/python.exe design/trace/trace_check.py
```
Do not regenerate `design/trace/*` or the unified plan.

## Commit block
`git add <only paths the item allows>`; `git commit -m "[GLM-NIGHT] <item>: <summary, 70 chars max>"` with body (what, how verified, files) ending `Co-Authored-By: GLM Agent <noreply@example.com>`. Never `git add -A`, never push, never amend, never force, never `--no-verify`. Work only on `glm-night/20261204-b`.

## Hard rules
1. Never decide an owner decision. Owner answers, quoted: MC/DC is 'Masking + document gap'; a GCC older than 14 is 'Say not available'; 'GCC only'; compiler 'Docker gcc:14'. A real GCC 14.4.0 is available ONLY as the local Docker image `gcc:14`: `MSYS_NO_PATHCONV=1 docker run --rm --network none -v <absolute temp dir>:/w gcc:14 sh -c '...'`. Never pull images, never install a compiler, never mount anything but a new temp directory holding copies, never put a delete command inside the container script (use a fresh directory instead). The test suite must not need Docker: commit captured output as fixtures with the commands used. If Docker is not running, record `SKIPPED (docker)` for items that need it. Open owner decisions, never decide them: how incomplete -O2 MC/DC counts are treated; MC/DC sections in PDF and text reports; the JUnit hostname digest; ADR-007; SRS-Q9. Call wrapping uses weak symbols (merged). Before using `xfail`, run the test without it and confirm it fails for the stated reason. Answered decisions are quoted verbatim inside the items that use them.
2. Do not edit `SRS-001-requirements.md`, ADR files, `LICENSE`, `LICENSEES`, `aidlc/`, `.claude/`, `vcast-findings/`, `spikes/`, `pyproject.toml`, `EXEC-PLAN-001-*`, `PLAN-001-*`, or the other lane's ledger. No item may edit `design/`.
3. Never copy code, strings or identifiers from `vcast-findings/` into `src/`.
4. No PR or issue writes, no board writes, no network from product code or tests, no new runtime dependencies, no secrets.
5. Never delete or weaken tests or gates. A real failure you cannot fix: `xfail(strict=True, reason=...)` plus a ledger note.
6. Each lane owns its `src/ectt/<pkg>/` and `tests/<pkg>/` for the packages named in its items. Never touch the other lane's packages.

## Blockers never stop the run
If an item needs a human (decision, review, hardware, missing input, unresolvable ambiguity): do not wait. Write NO code for the blocked part, append a row to `docs/glm-night/overnight-20261204/SECOND_PASS_B.md` (what is needed, why), mark the ledger row `SECOND-PASS` (or PARTIAL if an increment landed), `git restore` only your own uncommitted edits, and start the next item. Dependents become `SKIPPED (dep)`.

## Budget and clock
- Items are in priority order; estimates are rough. Keep a running cumulative estimate in the ledger (use the ZAI usage counter if available).
- Per-item hard cap is stated in each item (1.3 x estimate). At the cap or after 3 failed gate attempts: PARTIAL, commit what is green, move on.
- Stop starting new items when the ZAI usage counter shows your lane has used 1,450k tokens (if there is no counter, ignore this token limit) OR the local time reaches 05:30, whichever comes first. If you run out of items before then, stop and write the summary.
- Then finish the current item, write `docs/glm-night/overnight-20261204/LANE_B_SUMMARY.md` (counts per state, every PARTIAL/SKIPPED/SECOND-PASS with reason, shared-file changes needed, final gate output), commit it, stop.

## Queue
### 1. B1: End-to-end run on a small sample project

- Estimate 240k tokens, hard cap 312k, or 3 failed gate attempts, then PARTIAL and move on.
- Goal: Write a small multi-file C sample under tests/e2e/sample/ (a few functions with branches, a global, a dependency to stub; no standard headers). Drive the real code: analyse, generate harness and stubs, compile and run with Docker gcc:14 with coverage and MC/DC, read the results, merge two runs, write the HTML report. Commit the captured outputs so the test suite checks the chain without Docker. Do not fix product code: every step that does not work or needs a workaround is a finding, listed in docs/glm-night/overnight-20261204/e2e-findings.md with the exact command and error.
- Allowed paths: `tests/e2e/`, `docs/glm-night/overnight-20261204/`, `docs/glm-night/overnight-20261204/LANE_B_LEDGER.md`, `docs/glm-night/overnight-20261204/SECOND_PASS_B.md`. Anything else: do not edit; write the needed change in the second-pass file.
- Done when: tests pass (happy path plus at least two error cases where code changed), full gate green, one commit, one ledger row.

### 2. B3: Correct the MC/DC corpus explanations

- Estimate 80k tokens, hard cap 104k, or 3 failed gate attempts, then PARTIAL and move on.
- Goal: In tests/cov/corpus/expected/divergent.json the reason given for index 1 says the decision outcome stays 1 while also calling the condition shown to decide. Check every 'why' text in the corpus against the masking rule it claims and rewrite any that is wrong or self-contradictory. Expected values change only with a written derivation and never merely to match GCC.
- Allowed paths: `tests/cov/`, `docs/glm-night/overnight-20261204/LANE_B_LEDGER.md`, `docs/glm-night/overnight-20261204/SECOND_PASS_B.md`. Anything else: do not edit; write the needed change in the second-pass file.
- Done when: tests pass (happy path plus at least two error cases where code changed), full gate green, one commit, one ledger row.

### 3. B2: Say in reports when a wrapped build tested a modified copy

- Estimate 150k tokens, hard cap 195k, or 3 failed gate attempts, then PARTIAL and move on.
- Goal: Call wrapping of a static function compiles a modified copy of the source and marks it in the generated C, but no report reads that. Add an optional input to the report model and HTML report listing the copied file, the functions and the removed keywords, with a plain statement that a copy was tested. Existing reports without it stay byte-identical. Import only narrow data from other packages. Wiring a caller is out of scope: record it as a second-pass row.
- Allowed paths: `src/ectt/rep/`, `tests/rep/`, `docs/glm-night/overnight-20261204/LANE_B_LEDGER.md`, `docs/glm-night/overnight-20261204/SECOND_PASS_B.md`. Anything else: do not edit; write the needed change in the second-pass file.
- Done when: tests pass (happy path plus at least two error cases where code changed), full gate green, one commit, one ledger row.

### 4. B5: Tests for the host result reader against hostile output

- Estimate 120k tokens, hard cap 156k, or 3 failed gate attempts, then PARTIAL and move on.
- Goal: Tests only. Seeded random and hand-written hostile result streams (truncated, interleaved, huge numbers, control characters, duplicate test ids) fed to the host result reader: it must never report a pass that the stream does not support. A real defect is pinned with a strict xfail and a second-pass row.
- Allowed paths: `tests/exh/`, `docs/glm-night/overnight-20261204/LANE_B_LEDGER.md`, `docs/glm-night/overnight-20261204/SECOND_PASS_B.md`. Anything else: do not edit; write the needed change in the second-pass file.
- Done when: tests pass (happy path plus at least two error cases where code changed), full gate green, one commit, one ledger row.

### 5. B4: DRAFT user page for generating tests

- Estimate 110k tokens, hard cap 143k, or 3 failed gate attempts, then PARTIAL and move on.
- Goal: Write docs/user/generation.md (DRAFT): what can be generated today, call wrapping and its modified-copy rule, the types that are refused, what needs a compiler. Describe only what exists; run each example. Keep the page tests green.
- Allowed paths: `docs/user/`, `tests/core/`, `docs/glm-night/overnight-20261204/LANE_B_LEDGER.md`, `docs/glm-night/overnight-20261204/SECOND_PASS_B.md`. Anything else: do not edit; write the needed change in the second-pass file.
- Done when: tests pass (happy path plus at least two error cases where code changed), full gate green, one commit, one ledger row.

## End
Listed total 700k tokens.

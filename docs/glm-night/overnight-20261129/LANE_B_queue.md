# Overnight GLM queue, lane B (generated; do not edit, regenerate)

You are an unattended executor on the ZAI harness. No human will answer. For any ambiguity, take the most conservative reading, write the assumption in the ledger, continue.

## Setup (once)
```
cd /e/projects/UDS_Simulator/Unit
git worktree add ../wt-night-29b -b glm-night/20261129-b main
cd ../wt-night-29b
python -m venv .venv
.venv/Scripts/python.exe -m pip install -e ".[dev]"
```
Baseline at the branch point (local `main` 2e079ad): 4212 passed, 6 skipped, 2 xfailed; ruff, mypy, plan_check, trace_check all clean. Create `docs/glm-night/overnight-20261129/LANE_B_LEDGER.md` with header `| item | state | commit | est tokens | cumulative | notes |` if missing, and `docs/glm-night/overnight-20261129/SECOND_PASS_B.md` with header `| item | what is needed | why it needs a human | where |`.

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
`git add <only paths the item allows>`; `git commit -m "[GLM-NIGHT] <item>: <summary, 70 chars max>"` with body (what, how verified, files) ending `Co-Authored-By: GLM Agent <noreply@example.com>`. Never `git add -A`, never push, never amend, never force, never `--no-verify`. Work only on `glm-night/20261129-b`.

## Hard rules
1. Never decide an owner decision. Owner answers, quoted: MC/DC is 'Masking + document gap'; a GCC older than 14 is 'Say not available'; 'GCC only'; compiler 'Docker gcc:14'. A real GCC 14.4.0 is available ONLY as the local Docker image `gcc:14`: `MSYS_NO_PATHCONV=1 docker run --rm --network none -v <absolute temp dir>:/w gcc:14 sh -c '...'`. Never pull images, never install a compiler, never mount anything but a new temp directory holding copies, never put a delete command inside the container script (use a fresh directory instead). The test suite must not need Docker: commit captured output as fixtures with the commands used. If Docker is not running, record `SKIPPED (docker)` for items that need it. Open owner decisions, never decide them: how incomplete -O2 MC/DC counts are treated; which mechanism replaces the call-wrap seam; MC/DC sections in PDF and text reports; the JUnit hostname digest; ADR-007; SRS-Q9. Before using `xfail`, run the test without it and confirm it fails for the stated reason. Answered decisions are quoted verbatim inside the items that use them.
2. Do not edit `SRS-001-requirements.md`, ADR files, `LICENSE`, `LICENSEES`, `aidlc/`, `.claude/`, `vcast-findings/`, `spikes/`, `pyproject.toml`, `EXEC-PLAN-001-*`, `PLAN-001-*`, or the other lane's ledger. No item may edit `design/`.
3. Never copy code, strings or identifiers from `vcast-findings/` into `src/`.
4. No PR or issue writes, no board writes, no network from product code or tests, no new runtime dependencies, no secrets.
5. Never delete or weaken tests or gates. A real failure you cannot fix: `xfail(strict=True, reason=...)` plus a ledger note.
6. Each lane owns its `src/ectt/<pkg>/` and `tests/<pkg>/` for the packages named in its items. Never touch the other lane's packages.

## Blockers never stop the run
If an item needs a human (decision, review, hardware, missing input, unresolvable ambiguity): do not wait. Write NO code for the blocked part, append a row to `docs/glm-night/overnight-20261129/SECOND_PASS_B.md` (what is needed, why), mark the ledger row `SECOND-PASS` (or PARTIAL if an increment landed), `git restore` only your own uncommitted edits, and start the next item. Dependents become `SKIPPED (dep)`.

## Budget and clock
- Items are in priority order; estimates are rough. Keep a running cumulative estimate in the ledger (use the ZAI usage counter if available).
- Per-item hard cap is stated in each item (1.3 x estimate). At the cap or after 3 failed gate attempts: PARTIAL, commit what is green, move on.
- Stop starting new items when the ZAI usage counter shows your lane has used 1,450k tokens (if there is no counter, ignore this token limit) OR the local time reaches 05:30, whichever comes first. If you run out of items before then, stop and write the summary.
- Then finish the current item, write `docs/glm-night/overnight-20261129/LANE_B_SUMMARY.md` (counts per state, every PARTIAL/SKIPPED/SECOND-PASS with reason, shared-file changes needed, final gate output), commit it, stop.

## Queue
### 1. B1: Settle the two MC/DC corpus disagreements

- Estimate 100k tokens, hard cap 130k, or 3 failed gate attempts, then PARTIAL and move on.
- Goal: tests/cov/test_mcdc_corpus.py keeps `coupled` and `divergent` as strict xfail because GCC disagrees with the hand-computed values. Re-derive each by hand from the masking rules, step by step, in tests/cov/corpus/README.md. Only if the derivation shows the hand value was wrong, correct it and remove the xfail, keeping the old value and why it was wrong. If it shows GCC differs from masking MC/DC, keep the xfail and record that as a finding with a second-pass row. Never change an expectation just to match.
- Allowed paths: `tests/cov/`, `docs/glm-night/overnight-20261129/LANE_B_LEDGER.md`, `docs/glm-night/overnight-20261129/SECOND_PASS_B.md`. Anything else: do not edit; write the needed change in the second-pass file.
- Done when: tests pass (happy path plus at least two error cases where code changed), full gate green, one commit, one ledger row.

### 2. B3: Condition direction on more C shapes

- Estimate 160k tokens, hard cap 208k, or 3 failed gate attempts, then PARTIAL and move on.
- Goal: Direction handling (`negated`, ternary unknown) was verified on small cases. With Docker, try nested ternaries, `!` around macros, `x == 0` / `!= 0` chains, `!!` in loops, switch inside conditions, bool and pointer conditions, each called once with known values. Any case where ectt.cov reports a direction that is not the real value is a bug: add the fixture and make cov report unknown (None) unless the rule is certain.
- Allowed paths: `src/ectt/cov/`, `tests/cov/`, `docs/glm-night/overnight-20261129/LANE_B_LEDGER.md`, `docs/glm-night/overnight-20261129/SECOND_PASS_B.md`. Anything else: do not edit; write the needed change in the second-pass file.
- Done when: tests pass (happy path plus at least two error cases where code changed), full gate green, one commit, one ledger row.

### 3. B2: Study MC/DC records at -O2

- Estimate 130k tokens, hard cap 169k, or 3 failed gate attempts, then PARTIAL and move on.
- Goal: With Docker, compare condition records at -O0 and -O2 over the corpus and the polarity fixtures: which decisions vanish, move line, or change true/false direction. Tests pin what is observed. Write the findings and the options for the owner in docs/proposals/mcdc-O2-DRAFT.md. Change no product behaviour.
- Allowed paths: `tests/cov/`, `docs/proposals/mcdc-O2-DRAFT.md`, `docs/glm-night/overnight-20261129/LANE_B_LEDGER.md`, `docs/glm-night/overnight-20261129/SECOND_PASS_B.md`. Anything else: do not edit; write the needed change in the second-pass file.
- Done when: tests pass (happy path plus at least two error cases where code changed), full gate green, one commit, one ledger row.

### 4. B4: Update the DRAFT user pages for MC/DC and the new commands

- Estimate 130k tokens, hard cap 169k, or 3 failed gate attempts, then PARTIAL and move on.
- Goal: Check every page in docs/user/ against the code and fix what is out of date, especially coverage, MC/DC, thresholds and the command list. Keep the DRAFT marks. Describe only what exists. Keep the page tests green.
- Allowed paths: `docs/user/`, `tests/core/`, `docs/glm-night/overnight-20261129/LANE_B_LEDGER.md`, `docs/glm-night/overnight-20261129/SECOND_PASS_B.md`. Anything else: do not edit; write the needed change in the second-pass file.
- Done when: tests pass (happy path plus at least two error cases where code changed), full gate green, one commit, one ledger row.

### 5. B5: Mutation-style tests for thresholds and report rendering

- Estimate 130k tokens, hard cap 169k, or 3 failed gate attempts, then PARTIAL and move on.
- Goal: Tests only. Hand-written mutants in a temp copy of src/ectt/cov, src/ectt/rep and src/ectt/prj for the MC/DC thresholds and report code; add tests for survivors. Report to docs/glm-night/overnight-20261129/mutation-mcdc-thresholds.md. No src/ edits.
- Allowed paths: `tests/cov/`, `tests/rep/`, `tests/prj/`, `docs/glm-night/overnight-20261129/`, `docs/glm-night/overnight-20261129/LANE_B_LEDGER.md`, `docs/glm-night/overnight-20261129/SECOND_PASS_B.md`. Anything else: do not edit; write the needed change in the second-pass file.
- Done when: tests pass (happy path plus at least two error cases where code changed), full gate green, one commit, one ledger row.

## End
Listed total 650k tokens.

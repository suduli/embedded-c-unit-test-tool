# Overnight GLM queue, lane A (generated; do not edit, regenerate)

You are an unattended executor on the ZAI harness. No human will answer. For any ambiguity, take the most conservative reading, write the assumption in the ledger, continue.

## Setup (once)
```
cd /e/projects/UDS_Simulator/Unit
git worktree add ../wt-night-04a -b glm-night/20261204-a main
cd ../wt-night-04a
python -m venv .venv
.venv/Scripts/python.exe -m pip install -e ".[dev]"
```
Baseline at the branch point (local `main` cc38378): 4304 passed, 6 skipped; ruff, mypy, plan_check, trace_check all clean. Create `docs/glm-night/overnight-20261204/LANE_A_LEDGER.md` with header `| item | state | commit | est tokens | cumulative | notes |` if missing, and `docs/glm-night/overnight-20261204/SECOND_PASS_A.md` with header `| item | what is needed | why it needs a human | where |`.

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
`git add <only paths the item allows>`; `git commit -m "[GLM-NIGHT] <item>: <summary, 70 chars max>"` with body (what, how verified, files) ending `Co-Authored-By: GLM Agent <noreply@example.com>`. Never `git add -A`, never push, never amend, never force, never `--no-verify`. Work only on `glm-night/20261204-a`.

## Hard rules
1. Never decide an owner decision. Owner answers, quoted: MC/DC is 'Masking + document gap'; a GCC older than 14 is 'Say not available'; 'GCC only'; compiler 'Docker gcc:14'. A real GCC 14.4.0 is available ONLY as the local Docker image `gcc:14`: `MSYS_NO_PATHCONV=1 docker run --rm --network none -v <absolute temp dir>:/w gcc:14 sh -c '...'`. Never pull images, never install a compiler, never mount anything but a new temp directory holding copies, never put a delete command inside the container script (use a fresh directory instead). The test suite must not need Docker: commit captured output as fixtures with the commands used. If Docker is not running, record `SKIPPED (docker)` for items that need it. Open owner decisions, never decide them: how incomplete -O2 MC/DC counts are treated; MC/DC sections in PDF and text reports; the JUnit hostname digest; ADR-007; SRS-Q9. Call wrapping uses weak symbols (merged). Before using `xfail`, run the test without it and confirm it fails for the stated reason. Answered decisions are quoted verbatim inside the items that use them.
2. Do not edit `SRS-001-requirements.md`, ADR files, `LICENSE`, `LICENSEES`, `aidlc/`, `.claude/`, `vcast-findings/`, `spikes/`, `pyproject.toml`, `EXEC-PLAN-001-*`, `PLAN-001-*`, or the other lane's ledger. No item may edit `design/`.
3. Never copy code, strings or identifiers from `vcast-findings/` into `src/`.
4. No PR or issue writes, no board writes, no network from product code or tests, no new runtime dependencies, no secrets.
5. Never delete or weaken tests or gates. A real failure you cannot fix: `xfail(strict=True, reason=...)` plus a ledger note.
6. Each lane owns its `src/ectt/<pkg>/` and `tests/<pkg>/` for the packages named in its items. Never touch the other lane's packages.

## Blockers never stop the run
If an item needs a human (decision, review, hardware, missing input, unresolvable ambiguity): do not wait. Write NO code for the blocked part, append a row to `docs/glm-night/overnight-20261204/SECOND_PASS_A.md` (what is needed, why), mark the ledger row `SECOND-PASS` (or PARTIAL if an increment landed), `git restore` only your own uncommitted edits, and start the next item. Dependents become `SKIPPED (dep)`.

## Budget and clock
- Items are in priority order; estimates are rough. Keep a running cumulative estimate in the ledger (use the ZAI usage counter if available).
- Per-item hard cap is stated in each item (1.3 x estimate). At the cap or after 3 failed gate attempts: PARTIAL, commit what is green, move on.
- Stop starting new items when the ZAI usage counter shows your lane has used 1,450k tokens (if there is no counter, ignore this token limit) OR the local time reaches 05:30, whichever comes first. If you run out of items before then, stop and write the summary.
- Then finish the current item, write `docs/glm-night/overnight-20261204/LANE_A_SUMMARY.md` (counts per state, every PARTIAL/SKIPPED/SECOND-PASS with reason, shared-file changes needed, final gate output), commit it, stop.

## Queue
### 1. A1: Analyse code that includes standard headers

- Estimate 220k tokens, hard cap 286k, or 3 failed gate attempts, then PARTIAL and move on.
- Goal: Real embedded C includes <stdint.h>, <stdbool.h> and <stddef.h>, and the libclang used for analysis has no builtin headers, so such units fail to parse. Let the analyzer take the configured compiler's system include directories (probe them through an injected runner, e.g. the output of `-E -v`; capture the real gcc:14 output with Docker as a fixture) and pass them as system includes. Never ship or copy compiler headers into the repository. A failed probe is a named result, never a silent guess. Tests need no Docker. Record what was done in docs/verification/WP-ANA-system-headers-analysis.md in the style of the existing notes.
- Allowed paths: `src/ectt/ana/`, `src/ectt/tch/`, `src/ectt/ing/`, `tests/ana/`, `tests/tch/`, `tests/ing/`, `docs/verification/WP-ANA-system-headers-analysis.md`, `docs/glm-night/overnight-20261204/LANE_A_LEDGER.md`, `docs/glm-night/overnight-20261204/SECOND_PASS_A.md`. Anything else: do not edit; write the needed change in the second-pass file.
- Done when: tests pass (happy path plus at least two error cases where code changed), full gate green, one commit, one ledger row.

### 2. A2: Spell pointer and function-pointer parameters in generated code

- Estimate 220k tokens, hard cap 286k, or 3 failed gate attempts, then PARTIAL and move on.
- Goal: Pointer-typed parameters render the 'unresolved' marker and raw function-pointer spellings cannot be expressed (see 'Not checked' in the GEN compile note). Record what is needed in the analysis model (new schema version only if required; update every consumer that pins the version) and spell them correctly, or refuse by name. Compile the results with -Wall -Wextra -Werror. Tests: pointer to base, to struct, const forms, pointer to pointer, array parameter, function pointer, refusal case. Record what was done in docs/verification/WP-GEN-compile-check-analysis.md in the style of the existing notes.
- Allowed paths: `src/ectt/ana/`, `src/ectt/gen/`, `src/ectt/mig/`, `tests/ana/`, `tests/gen/`, `tests/mig/`, `docs/reference/`, `docs/verification/WP-GEN-compile-check-analysis.md`, `docs/glm-night/overnight-20261204/LANE_A_LEDGER.md`, `docs/glm-night/overnight-20261204/SECOND_PASS_A.md`. Anything else: do not edit; write the needed change in the second-pass file.
- Done when: tests pass (happy path plus at least two error cases where code changed), full gate green, one commit, one ledger row.

### 3. A3: A command that generates the harness and stubs

- Estimate 220k tokens, hard cap 286k, or 3 failed gate attempts, then PARTIAL and move on.
- Goal: Nothing in src/ calls the stub generators and there is no command to generate a harness. Add one operation to the default catalogue and the CLI that takes an analysis model and a unit and writes harness and stubs into an output root (confined, deterministic, no overwrite of user edits: reuse the regeneration contract), passing headers= where the model needs it. Stable exit codes. Compile the written output with Docker once and record it. Tests: happy path, unknown unit, existing edited file, byte-stable output.
- Allowed paths: `src/ectt/cli/`, `src/ectt/api/`, `src/ectt/gen/`, `tests/cli/`, `tests/api/`, `tests/gen/`, `docs/reference/`, `docs/glm-night/overnight-20261204/LANE_A_LEDGER.md`, `docs/glm-night/overnight-20261204/SECOND_PASS_A.md`. Anything else: do not edit; write the needed change in the second-pass file.
- Done when: tests pass (happy path plus at least two error cases where code changed), full gate green, one commit, one ledger row.

### 4. A4: Unit-under-test calls with bool, enum and floating results

- Estimate 170k tokens, hard cap 221k, or 3 failed gate attempts, then PARTIAL and move on.
- Goal: UutCall supports integer scalar results only. Add _Bool, enum and floating results (floating with an explicit tolerance, never exact equality by default); anything else stays refused by name. Read the host result protocol first: if a value cannot be carried faithfully, refuse it and record a second-pass row rather than change the protocol. Compile and run one pass and one fail case of each with Docker.
- Allowed paths: `src/ectt/gen/`, `tests/gen/`, `docs/verification/WP-GEN-compile-check-analysis.md`, `docs/glm-night/overnight-20261204/LANE_A_LEDGER.md`, `docs/glm-night/overnight-20261204/SECOND_PASS_A.md`. Anything else: do not edit; write the needed change in the second-pass file.
- Done when: tests pass (happy path plus at least two error cases where code changed), full gate green, one commit, one ledger row.

### 5. A5: Mutation-style tests for the new analyzer and generator code

- Estimate 130k tokens, hard cap 169k, or 3 failed gate attempts, then PARTIAL and move on.
- Goal: Tests only. Hand-written mutants in a temp copy of the code added by A1 to A4; add tests for survivors. Run a canary mutant first to prove the shadow copy is really what is tested. Report to docs/glm-night/overnight-20261204/mutation-ana-gen.md. No src/ edits.
- Allowed paths: `tests/ana/`, `tests/gen/`, `tests/cli/`, `docs/glm-night/overnight-20261204/`, `docs/glm-night/overnight-20261204/LANE_A_LEDGER.md`, `docs/glm-night/overnight-20261204/SECOND_PASS_A.md`. Anything else: do not edit; write the needed change in the second-pass file.
- Done when: tests pass (happy path plus at least two error cases where code changed), full gate green, one commit, one ledger row.

## End
Listed total 960k tokens.

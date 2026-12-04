# Overnight GLM queue, lane A (generated; do not edit, regenerate)

You are an unattended executor on the ZAI harness. No human will answer. For any ambiguity, take the most conservative reading, write the assumption in the ledger, continue.

## Setup (once)
```
cd /e/projects/UDS_Simulator/Unit
git worktree add ../wt-night-29a -b glm-night/20261129-a main
cd ../wt-night-29a
python -m venv .venv
.venv/Scripts/python.exe -m pip install -e ".[dev]"
```
Baseline at the branch point (local `main` 2e079ad): 4212 passed, 6 skipped, 2 xfailed; ruff, mypy, plan_check, trace_check all clean. Create `docs/glm-night/overnight-20261129/LANE_A_LEDGER.md` with header `| item | state | commit | est tokens | cumulative | notes |` if missing, and `docs/glm-night/overnight-20261129/SECOND_PASS_A.md` with header `| item | what is needed | why it needs a human | where |`.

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
`git add <only paths the item allows>`; `git commit -m "[GLM-NIGHT] <item>: <summary, 70 chars max>"` with body (what, how verified, files) ending `Co-Authored-By: GLM Agent <noreply@example.com>`. Never `git add -A`, never push, never amend, never force, never `--no-verify`. Work only on `glm-night/20261129-a`.

## Hard rules
1. Never decide an owner decision. Owner answers, quoted: MC/DC is 'Masking + document gap'; a GCC older than 14 is 'Say not available'; 'GCC only'; compiler 'Docker gcc:14'. A real GCC 14.4.0 is available ONLY as the local Docker image `gcc:14`: `MSYS_NO_PATHCONV=1 docker run --rm --network none -v <absolute temp dir>:/w gcc:14 sh -c '...'`. Never pull images, never install a compiler, never mount anything but a new temp directory holding copies, never put a delete command inside the container script (use a fresh directory instead). The test suite must not need Docker: commit captured output as fixtures with the commands used. If Docker is not running, record `SKIPPED (docker)` for items that need it. Open owner decisions, never decide them: how incomplete -O2 MC/DC counts are treated; which mechanism replaces the call-wrap seam; MC/DC sections in PDF and text reports; the JUnit hostname digest; ADR-007; SRS-Q9. Before using `xfail`, run the test without it and confirm it fails for the stated reason. Answered decisions are quoted verbatim inside the items that use them.
2. Do not edit `SRS-001-requirements.md`, ADR files, `LICENSE`, `LICENSEES`, `aidlc/`, `.claude/`, `vcast-findings/`, `spikes/`, `pyproject.toml`, `EXEC-PLAN-001-*`, `PLAN-001-*`, or the other lane's ledger. No item may edit `design/`.
3. Never copy code, strings or identifiers from `vcast-findings/` into `src/`.
4. No PR or issue writes, no board writes, no network from product code or tests, no new runtime dependencies, no secrets.
5. Never delete or weaken tests or gates. A real failure you cannot fix: `xfail(strict=True, reason=...)` plus a ledger note.
6. Each lane owns its `src/ectt/<pkg>/` and `tests/<pkg>/` for the packages named in its items. Never touch the other lane's packages.

## Blockers never stop the run
If an item needs a human (decision, review, hardware, missing input, unresolvable ambiguity): do not wait. Write NO code for the blocked part, append a row to `docs/glm-night/overnight-20261129/SECOND_PASS_A.md` (what is needed, why), mark the ledger row `SECOND-PASS` (or PARTIAL if an increment landed), `git restore` only your own uncommitted edits, and start the next item. Dependents become `SKIPPED (dep)`.

## Budget and clock
- Items are in priority order; estimates are rough. Keep a running cumulative estimate in the ledger (use the ZAI usage counter if available).
- Per-item hard cap is stated in each item (1.3 x estimate). At the cap or after 3 failed gate attempts: PARTIAL, commit what is green, move on.
- Stop starting new items when the ZAI usage counter shows your lane has used 1,450k tokens (if there is no counter, ignore this token limit) OR the local time reaches 05:30, whichever comes first. If you run out of items before then, stop and write the summary.
- Then finish the current item, write `docs/glm-night/overnight-20261129/LANE_A_SUMMARY.md` (counts per state, every PARTIAL/SKIPPED/SECOND-PASS with reason, shared-file changes needed, final gate output), commit it, stop.

## Queue
### 1. A1: Top-level const and volatile in the analysis model

- Estimate 200k tokens, hard cap 260k, or 3 failed gate attempts, then PARTIAL and move on.
- Goal: docs/verification/WP-GEN-compile-check-analysis.md open finding 1: `const int g;` or `volatile u16 s;` makes the harness declare an extern without the qualifier and GCC refuses it. Record top-level const/volatile for globals and parameters (schema 1.7 with a new schema file; update every consumer that pins 1.6, ectt.mig included), use it in generation, and compile qualified globals and parameters with -Wall -Wextra -Werror. Tests: const, volatile, both, pointer-to-const versus const pointer, older documents still read.
- Allowed paths: `src/ectt/ana/`, `src/ectt/gen/`, `src/ectt/mig/`, `tests/ana/`, `tests/gen/`, `tests/mig/`, `docs/reference/`, `docs/verification/WP-GEN-compile-check-analysis.md`, `docs/glm-night/overnight-20261129/LANE_A_LEDGER.md`, `docs/glm-night/overnight-20261129/SECOND_PASS_A.md`. Anything else: do not edit; write the needed change in the second-pass file.
- Done when: tests pass (happy path plus at least two error cases where code changed), full gate green, one commit, one ledger row.

### 2. A2: By-value struct, union, enum and anonymous types without headers=

- Estimate 200k tokens, hard cap 260k, or 3 failed gate attempts, then PARTIAL and move on.
- Goal: Open finding 3 of the same note: without headers= these cannot be generated. Emit the needed type definitions from the analysis model, or refuse each unsupported type by name; never emit C that does not compile. Compile the shapes unit with GCC. Tests: nested struct, union, enum, anonymous member, refusal case.
- Allowed paths: `src/ectt/gen/`, `tests/gen/`, `docs/verification/WP-GEN-compile-check-analysis.md`, `docs/glm-night/overnight-20261129/LANE_A_LEDGER.md`, `docs/glm-night/overnight-20261129/SECOND_PASS_A.md`. Anything else: do not edit; write the needed change in the second-pass file.
- Done when: tests pass (happy path plus at least two error cases where code changed), full gate green, one commit, one ledger row.

### 3. A3: Make generated cases call the unit under test

- Estimate 220k tokens, hard cap 286k, or 3 failed gate attempts, then PARTIAL and move on.
- Goal: Check whether a generated harness actually calls the unit under test and compares its result. Where it does not, wire it so that one passing and one deliberately failing case report pass and fail when compiled and run with GCC. Say in the ledger exactly what was already working before you changed anything. Use no downloaded framework sources: a minimal local stand-in header is allowed and must be named as such.
- Allowed paths: `src/ectt/gen/`, `tests/gen/`, `docs/verification/WP-GEN-compile-check-analysis.md`, `docs/glm-night/overnight-20261129/LANE_A_LEDGER.md`, `docs/glm-night/overnight-20261129/SECOND_PASS_A.md`. Anything else: do not edit; write the needed change in the second-pass file.
- Done when: tests pass (happy path plus at least two error cases where code changed), full gate green, one commit, one ledger row.

### 4. A4: Show per-decision MC/DC detail in reports produced from the command line

- Estimate 150k tokens, hard cap 195k, or 3 failed gate attempts, then PARTIAL and move on.
- Goal: render_html accepts MC/DC results but no caller passes them. Pass the McdcResult from the coverage-run path into render_html so a command-line run can write an HTML report with per-decision detail. Do not change PDF or text reports (owner decision). Tests: report with MC/DC, unavailable reason shown, no MC/DC requested.
- Allowed paths: `src/ectt/cli/`, `tests/cli/`, `docs/glm-night/overnight-20261129/LANE_A_LEDGER.md`, `docs/glm-night/overnight-20261129/SECOND_PASS_A.md`. Anything else: do not edit; write the needed change in the second-pass file.
- Done when: tests pass (happy path plus at least two error cases where code changed), full gate green, one commit, one ledger row.

### 5. A5: Fold coverage-run and the cbt commands into the default catalogue

- Estimate 160k tokens, hard cap 208k, or 3 failed gate attempts, then PARTIAL and move on.
- Goal: The coverage-run and cbt-* operations register through their own catalogue extensions. Fold them into default_catalogue (src/ectt/api) so they publish like every other operation, and give the parser per-command arguments from the catalogue. Keep names, arguments and exit codes unchanged. Tests: one catalogue, public surface, each command still parses as before.
- Allowed paths: `src/ectt/api/`, `src/ectt/cli/`, `tests/api/`, `tests/cli/`, `docs/reference/`, `docs/glm-night/overnight-20261129/LANE_A_LEDGER.md`, `docs/glm-night/overnight-20261129/SECOND_PASS_A.md`. Anything else: do not edit; write the needed change in the second-pass file.
- Done when: tests pass (happy path plus at least two error cases where code changed), full gate green, one commit, one ledger row.

## End
Listed total 930k tokens.

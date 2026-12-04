# Lane B summary — overnight 2026-11-29 queue (run 2026-11-29 11:29 → ~13:20 +0530)

Branch `glm-night/20261129-b` (worktree `../wt-night-29b`), branched from
local main bb538f8 (the queue baseline names 2e079ad; bb538f8 adds only this
queue's docs). All commits are local; nothing was pushed, amended, or
force-written.

## Counts per state

| state | count | items |
|---|---|---|
| DONE | 5 | B1, B3, B2, B4, B5 (executed in queue order) |
| PARTIAL | 0 | — |
| SKIPPED (docker) | 0 | Docker WAS running this run (server 29.9.3, local gcc:14 image 6afe6f6b109b) — both capture items executed for real |
| SECOND-PASS (whole item) | 0 | — |

One commit per item, each with one ledger row and a green full gate at the
commit point:

| item | commit | summary |
|---|---|---|
| B1 | de00be8 | Both corpus disagreements re-derived by hand step by step (README "Settled disagreements", attribution rule stated in full): BOTH hand values were WRONG, GCC matches masking MC/DC — coupled a=(T,F)/6 (arm 1 masked at the \|\| by arm 2's true), divergent a@2=(F,T)/4 (arm 2 IS evaluated in (0,1); the old "never evaluated" claim was factually wrong). Corrected, old values + why-wrong kept, both strict xfails removed. |
| B3 | 24a508e | New real-gcc:14 fixture gcc14-shapes2/ (nested/negated ternaries, ! around macros, == 0 / != 0 chains, !! in loops, switch in conditions, _Bool/pointer conditions, ternary-in-condition). NO BUG: every direction ectt.cov reports is the real leaf value or None. Observations: a switch emits no record; GCC flattens a ternary nested in a condition into one record (reads unknown, source decisions no_condition_record). No src/ change needed. |
| B2 | 63e3eb8 | Captures: polarity1/2 at -O2 plain and -fno-inline (identical), polarity-var (volatile args) at -O0/-O2. Pinned: value decisions VANISH at -O2; surviving records MERGE on the same lines; merged records show nothing for single-call programs (not constant-propagation, not inlining); through measure_mcdc NO source decision ever gets a claimed direction at -O2 — data is lost, never invented. docs/proposals/mcdc-O2-DRAFT.md: findings + four options for the owner; the owner decision on incomplete -O2 MC/DC counts NOT made. No product behaviour changed. |
| B4 | a0eaea2 | Every docs/user page checked against the code; the accurate ones left alone (command list, sanitizer modes, compile-database). mcdc.md refreshed (settled attribution rule, new record shapes, pinned -O2 findings). NEW coverage.md (DRAFT, unindexed). tests/core/test_user_docs.py now enforces command+API surface on ALL user pages. |
| B5 | 8c3a2b1 | Shadow-tree mutation battery, 14 hand-written mutants over cov/thresholds, cov/mcdc, cov/merge, rep/html, rep/certification, rep/model, prj/thresholds: **14/14 KILLED, 0 survivors** — no new tests owed. Two runner defects found and fixed while building (paths-ini splitting; pyproject pythonpath beating PYTHONPATH), proven with a canary before trusting verdicts. |

Suite went 4220 collected (at setup) → 4239 passed / 6 skipped at the end
(+25 tests: 2 corpus xfail→passing comparisons net, 15 shapes2, 10 O2
polarity; B4/B5 added no new product tests, B5 added none by design).

## Every SECOND-PASS row with its reason

None. No item was blocked; Docker ran for the whole session and both
capture items executed for real. The open owner decisions are unchanged and
were not decided: how incomplete -O2 MC/DC counts are treated (now documented
with four options in docs/proposals/mcdc-O2-DRAFT.md), which mechanism
replaces the call-wrap seam, MC/DC sections in PDF and text reports, the
JUnit hostname digest, ADR-007, SRS-Q9. One owner convenience recorded in
the B4 ledger row: docs/user/coverage.md now exists unindexed — adding it to
the documentation index (ectt.core.docindex, outside this lane's paths) is
the owner's call.

## Assumptions recorded (queue preamble rule)

- The queue baseline named main 2e079ad; main had moved one commit further
  (bb538f8, this queue's own docs) when the run started. Branched from
  current main.
- The run started 2026-11-29 11:29 (+0530), in daylight rather than the
  overnight window the 05:30 rule was written for; the queue was launched
  explicitly, so all five items were executed and the assumption is recorded
  in the ledger.
- B1's dichotomy ("hand value wrong" vs "GCC differs from masking MC/DC")
  was decided by re-derivation, not by the capture: both disagreements
  resolved as hand-computation errors, so no finding row was written.

## Shared-file changes needed

None. Every file changed is inside this lane's allowed paths:
`tests/cov/`, `tests/rep/`, `tests/prj/`, `tests/core/` (B4's page tests),
`docs/user/`, `docs/proposals/mcdc-O2-DRAFT.md` (item-named), and this run's
ledger/summary/mutation files under `docs/glm-night/overnight-20261129/`.
No file outside the allowed paths was edited; `design/` untouched; lane A's
files untouched.

## Final gate output (at 8c3a2b1)

- pytest: `4239 passed, 6 skipped, 1 warning`
- ruff: `All checks passed!` (src + tests)
- mypy: `Success: no issues found in 206 source files`
- plan_check: clean (347 requirements / 345 allocations / 191 packages)
- trace_check: clean
- mutation battery: 14/14 killed, per-suite green baselines

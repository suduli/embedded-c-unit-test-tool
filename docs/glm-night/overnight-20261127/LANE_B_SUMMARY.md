# Lane B summary — overnight 2026-11-27 queue (run 2026-11-28 23:19 → 2026-11-29)

Branch `glm-night/20261127-b` (worktree `../wt-night-27b`), branched from local
main a59e257. All commits are local; nothing was pushed, amended, or force-written.

## Counts per state

| state | count | items |
|---|---|---|
| DONE | 5 | B2, B6, B4, B5, B7 |
| PARTIAL | 0 | — |
| SKIPPED (dep) | 0 | — |
| SECOND-PASS (whole item) | 0 | — |

One commit per item, each with one ledger row and a green full gate at the
commit point:

| item | commit | summary |
|---|---|---|
| B2 | bf47528 | Known-answer MC/DC corpus (TOOL-COV-210): hand-computed expectations written before any capture; mcdc case measured against the real gcc:14 fixture (12/30); matrix/nested_full/coupled/divergent pending capture; validator with named errors; the validator caught two of the author's own expectation slips. |
| B6 | 3383779 | End-to-end on the real fixtures (Docker down): reader→metrics→thresholds against hand-counted mcdc.c (16/17, 14/30, 8/9, 10/10), no-branch-record case, merge/quarantine/incomplete-exclusion on real artifacts; no bugs found in ectt.cov; 11-23 report observations #1 (text control chars) and #3 (lone surrogate) fixed, #2 (JUnit hostname) held as a decision. |
| B4 | f2df390 | `mcdc` in THRESHOLD_METRICS; project config accepts it generically; `mcdc_totals` makes every unmeasured MC/DC fail a configured minimum unless `allow_not_applicable` names it (the owner's GCC<14 rule); existing configs unchanged. |
| B5 | a687c1c | HTML per-decision MC/DC detail (shown / not shown / unknown, never "never"); form+mechanism stated; certification `mcdc_measured` claimed only from measured data, unique-cause a fixed never-claimed line; docs/user/mcdc.md DRAFT; WP-REP-04 analysis note. |
| B7 | 1706c7c | 9 hand-written MC/DC mutants, all killed by discriminating probes with pinned oracle outcomes; seeded (20261128) merge-order properties; 3 error cases; report in mutation-mcdc.md. |

Suite went 4075 collected (at setup) → 4132 passed / 10 skipped at the end
(+57 tests: 14 corpus incl. 4 capture-pending skips, 6 e2e cov, 11 robustness
re-pins, 6 threshold/prj, 9 html MC/DC, 4 certification MC/DC, 16 mutation/
property; net +4 skips are the pending-capture comparisons).

## Every SECOND-PASS row with its reason

Written to `SECOND_PASS_B.md` (none blocked an item; all are queued follow-ups):

1. **B2** — capture the four pending corpus cases at -O0 and every case at -O2
   with gcc:14, flip the expectations to captured. Reason: the Docker daemon
   was not running at any point of the run; the queue forbids pulling images
   or installing a compiler.
2. **B6** — capture a two-file-with-header program and -O2 runs for the e2e
   hand counts. Reason: same Docker constraint.
3. **B6** — decide whether JUnit keeps the definition digest in `hostname`.
   Reason: a pinned-interchange-format bytes decision, explicitly routed to a
   human by the 11-23 lane; not covered by the owner's 2026-11-27 answers.
4. **B5** — decide whether PDF/text get MC/DC sections, wire a caller that
   passes McdcResult into render_html (CLI/archive is another package), and
   whether measured-but-incomplete MC/DC may support the claim (today it may,
   matching the result's own status word). Reason: format surface, CLI
   ownership and claim strictness are owner calls.

## Assumptions recorded (queue preamble rule)

- The queue was written against main 3be82a9; main had moved to a59e257
  (tracker refresh only) when the run started. Branched from current main.
- The run started 2026-11-28 23:19 (+0530), outside the overnight window the
  05:30 rule was written for; the queue was launched explicitly, so all five
  items were executed and the assumption is recorded in the ledger.
- Docker down all run → per the queue, all capture work came from the
  committed fixtures and every fresh-capture need went to SECOND_PASS_B.
- B6's "fix the three report observations … only if they are in ectt.rep":
  all three are in ectt.rep; two were fixed (the text-report refusal follows
  the row's own "as the other formats now do" wording; the surrogate refusal
  is a named error replacing a bare crash, no valid output changes), the
  JUnit hostname one changes bytes consumers read on every valid report and
  was held as a decision.
- No owner decision was decided: ADR-007, SRS-Q9, the ADR-005 record location
  and PR #4 were not touched.

## Shared-file changes needed

None. Every file changed is inside this lane's allowed paths:
`tests/cov/`, `tests/rep/`, `src/ectt/rep/`, `src/ectt/cov/`, `src/ectt/prj/`
(only via tests — B7 edited no src), `docs/user/mcdc.md`,
`docs/verification/WP-REP-04-analysis.md`, and this run's ledger/second-pass/
summary/mutation-report under `docs/glm-night/overnight-20261127/`. No file
outside the allowed paths was edited; `design/` untouched; lane A's files
untouched.

## Final gate output (at 1706c7c)

- pytest: `4132 passed, 10 skipped, 1 warning` (10 skips: 4 pending-capture
  corpus comparisons + 6 pre-existing at the branch point)
- ruff: `All checks passed!` (src + tests)
- mypy: `Success: no issues found in 204 source files`
- plan_check: `PLAN check passed: 347 requirements; 345 unique primary
  allocations; 191 packages; 642 person-weeks; dependency lower bound 52
  weeks` — all priorities/phases/categories ok, UNALLOCATED 0
- trace_check: `OK: every in-scope requirement is allocated and the design
  graph is well formed`

# Proposed changes to Project #5 (2026-12-24)

Nothing has been changed. `tools/board/apply-board-updates.ps1` prints the commands;
`-Apply` runs them, `-Checked` includes the rows that wait on your own check.

Rows for PRs 490 and 509 were updated on 2026-12-26. The GUI and analysis work merged after 2026-12-24 (see
`docs/plans/project5-progress.md`) has no row here.

| Item | Now | Proposed | Evidence | Needs your check |
|---|---|---|---|---|
| #332 Windows golden mismatch | Backlog | Done | Windows job on main, 2026-12-23: 5472 passed, 6 skipped; `tests/e2e/test_chain.py` has no skip marker | no |
| #494 Studio workbench | none | Done | PR 509 merged in `1ab4efe` | yes |
| #477 Slow tree build | Verification | Done | merged in `9e8e38a` | yes: a 10,000-case project |
| #479 `#if 0` copies | Review | Done | PR 490 merged in `661828a` | yes |
| #496 Coverage in Tree runs | Backlog | Done | already in code; end-to-end test in PR 512 | yes |
| #500 draft title | Needs reconciliation | Backlog, retitled `[IMP-E3.S3] ...` | | no |
| Draft: E1 GUI epic | Needs reconciliation | archive (drop) | reconcile sheet | no |
| Draft: E1.S3.T1 | Needs reconciliation | archive (drop) | reconcile sheet | no |
| Drafts: E3.S3.T1, T2 | Needs reconciliation | archive, checklist lines in #500 | reconcile sheet | no |

## Labels of #48 and #49 (not applied by the script)

`#48 WP-ATG-02` is titled "Symbolic execution engine adapter" and `#49 WP-ATG-03` "Bounded model
checking engine". `src/ectt/atg/cbmc.py` says it implements WP-ATG-02, but CBMC is a bounded model
checker, and ADR-003 chose CBMC. Proposal: record the CBMC work against #49 (WP-ATG-03) and keep #48
(symbolic execution) as not started. This changes the register and PLAN-001, so it needs your decision.

## #113 correction (not applied by the script)

The verification note said requirement-to-test links were not carried by ReqIF. They are exported and
imported already; PR 524 corrects the note. Check the item's status with that in mind.

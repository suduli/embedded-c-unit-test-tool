# Next tasks — draft, 2026-11-29

Proposal only. Not added to the tracker or the board, and no night queue is generated from it.
Sources: night-27 `SECOND_PASS_A/B.md` and lane summaries, `WP-GEN-compile-check-analysis.md`
(PR #202, `origin/main` 2e079ad), and the saved tracker-sync notes.

**AI** = suits Claude or Codex on a higher-capability model.

## 1. Housekeeping (do first)

| ID | Task | Done when |
|---|---|---|
| H-1 | Commit the pending tracker edits on `docs/tracker-sync-night27` and merge with `origin/main` | Branch committed; sync check and both design gates pass |
| H-2 | Re-assess N27-A2, A3, B2, B6 now that PR #202 is merged | Each status backed by a test or capture named in the tracker notes |
| H-3 | Sync board 5 (still at f7e201e). Needs your approval | Board matches the tracker; importer preview shows no pending updates |
| H-4 | Remove merged worktrees and branches. Needs your approval | `git worktree list` shows only active work |

## 2. Engineering

| ID | Task | Done when | AI |
|---|---|---|---|
| E-1 | Add top-level `const`/`volatile` to the analysis model and use it in generation | Schema bumped; generated C for qualified globals and parameters compiles with `-Wall -Wextra -Werror` | yes |
| E-2 | Redesign the call-wrap seam (TOOL-STB-090). The current `#define` compiles but does not intercept. Needs decision O-2 | A test substitutes its own function and the substitution is observed at run time | yes |
| E-3 | Generate by-value struct, union, enum and anonymous types without `headers=` | The `shapes` case compiles, or each unsupported type is refused by name | yes |
| E-4 | Make generated cases call the unit under test | A generated harness runs the UUT and reports a real pass and fail | yes |
| E-5 | Finish the known-answer MC/DC corpus: coupled and divergent expectations | No case left pending; differences from unique-cause written down | yes |
| E-6 | Pass the MC/DC result from the CLI/archive layer into `render_html` | An HTML report produced by the CLI shows per-decision detail | no |
| E-7 | Add MC/DC form and mechanism to text, JSON and PDF reports. Needs decision O-3 | Every format states "masking" and the GCC mechanism | no |
| E-8 | Fold `coverage-run` and the `cbt-*` commands into `default_catalogue` | One catalogue; public-surface tests pass | no |

## 3. Decisions only you can make

| ID | Question |
|---|---|
| O-1 | How should incomplete MC/DC counts at `-O2` be treated, and may an incomplete result support the `mcdc_measured` claim? |
| O-2 | Which interception mechanism should replace the call-wrap seam? |
| O-3 | Do PDF and plain-text reports get an MC/DC section? |
| O-4 | Does JUnit keep the definition digest in the `hostname` attribute? |
| O-5 | Accept N27-B3 as delivered? |
| O-6 | Run or drop TASK-016 to TASK-024? |
| O-7 | ADR-007 (installer) and SRS §27 q9 (debugger front-end), which are still open |
| O-8 | Which delivered work packages are accepted? |

## Suggested order

H-1, H-2, then E-1, E-4, E-5. Take O-2 before E-2 and O-3 before E-7.

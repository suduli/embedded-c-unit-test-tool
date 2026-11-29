# Lane A summary — overnight 2026-11-27 (executed 2026-11-28)

Branch `glm-night/20261127-a`, worktree `wt-night-27a`, branched from local
`main` a59e257 (the queue's header named 3be82a9; main had moved by two
docs/CI merges, #199 and #200 — the setup block says branch from `main`, so
the run re-established its own baseline). No lane-B files touched at any
point; no cross-lane merge needed (lane B ran in its own worktree).

## Counts per state

| state | count | items |
|---|---|---|
| DONE | 3 | A2, A4, A5 |
| SECOND-PASS | 1 | A3 |
| PARTIAL | 0 | — |
| SKIPPED (dep) | 0 | — |
| (setup/baseline) | — | housekeeping rows in the ledger |

Tip at summary time: 84071bd (ledger row commit; the item commits are
84dbabf + 5a16ced [A2], 4d703ad + 54f22b1 [A4], 7b5b195 + 84071bd [A5]).

## SECOND-PASS items and reasons

- **A3 — compile the generated harnesses and stubs with a real compiler.**
  The whole item is a real-compiler compile/link/run check with the local
  `gcc:14` container at `-Wall -Wextra -Werror`. **Docker Desktop was not
  running** at execution time (`docker version` cannot reach the daemon
  pipe; the image is local and must never be pulled), no GCC exists on the
  host, and installing one is forbidden by hard rule 1. No code was written
  for the blocked part; the row is in `SECOND_PASS_A.md`. Re-run the item
  unchanged once Docker is up.

## Item notes

- **A2 (plan_mcdc applied, mapping, coverage-run):** `plan_cross_build`
  routes MC/DC through `plan_mcdc` — available ⇒ flags + plan carried on the
  result; unavailable ⇒ other coverage runs, reason carried; missing version
  evidence ⇒ fail-closed refusal. New `bld/coverage_map.py` maps unit paths
  onto gcov `file` names (refuses, never guesses). New CLI `coverage-run`
  command composes plan + mapping + `measure_mcdc` on caller-supplied
  evidence. 28 new tests; gate 4097 green. **The Docker full-run check was
  NOT executed** (Docker down): deferred with the commands recorded; the
  committed gcc14 fixtures pin the identical flag set.
- **A4 (exports):** the three SECOND_PASS_B (11-23) packages bound their
  declared-but-unbound names; per-package public-surface guards added.
  Observation recorded for the owner: submodule publication breadth is an
  API-surface decision (a cov-style "published ⇒ reachable" guard would fail
  today). Gate 4106 green.
- **A5 (mutation + seeded):** 20 hand-written mutants over ana/tch/bld, temp
  copy only: 19/20 round 1; survivor ANA-DEC-5 killed by an added
  macro-numbering test ⇒ 20/20 round 2. 6 seeded decision-extraction
  property tests (fixed seeds, generator oracle). Report:
  `mutation-ana-tch-bld.md`. Gate 4113 green.

## Shared-file changes needed (for the owner)

1. **Docker-dependent follow-ups:** start Docker Desktop, then (a) run the
   A2 full-run check through the new `coverage-run` path against real gcc:14
   output, (b) re-run item A3 unchanged.
2. **Catalogue folding (extends the standing 11-22/23 second-pass row):**
   the new `coverage-run` operation follows the same pattern as the cbt-*
   commands — registered via its own catalogue extension, not folded into
   `default_catalogue` (an ectt.api change outside this lane's paths). Fold
   it together with the cbt-* operations.
3. **Submodule publication breadth (A4 observation):** deciding which
   submodule-published names the ana/ing/tcm packages should re-export is an
   owner API-surface call; the guard deliberately does not assert it.

## Final gate output (at tip 84071bd, code state = 7b5b195)

```
pytest:   4113 passed, 6 skipped, 1 warning   (rc=0)
ruff:     All checks passed!                  (rc=0)
mypy:     Success: no issues found in 206 source files
plan_check: PLAN check passed: 347 requirements; 345 unique primary allocations;
            191 packages; 642 person-weeks; dependency lower bound 52 weeks
trace_check: OK: every in-scope requirement is allocated and the design graph
             is well formed (259 design elements)
```

Baseline at the branch point (re-established on a59e257): 4069 passed,
6 skipped; all five gates clean. Net tests this run: +44.

Notes: no ZAI usage counter was available in this harness — the 1,450k
token stop rule was ignored per the plan's own instruction; the clock stop
(05:30) was not reached. Scratch logs (pytest-baseline.log, gate*.log,
mutation-r1.log, …) are untracked in the worktree root and deliberately not
committed.

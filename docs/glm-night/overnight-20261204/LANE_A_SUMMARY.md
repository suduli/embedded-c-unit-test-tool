# Lane A summary — overnight 2026-12-04/05

Branch `glm-night/20261204-a` (worktree `E:/projects/UDS_Simulator/wt-night-04a`), base `main` at 78776d3.
Not pushed. No PR, no board writes.

## Counts per state

| State | Count | Items |
|---|---|---|
| DONE | 5 | A1, A2, A3, A4, A5 |
| PARTIAL | 0 | — |
| SKIPPED | 0 | — |
| SECOND-PASS (item-level) | 0 | — |
| Second-pass rows recorded | 1 | `long double` results, under A4 (see `SECOND_PASS_A.md`) |

## Commits (oldest first)

| Item | Commit | Summary |
|---|---|---|
| A1 | 7c40bea | Pass the compiler's system include dirs to libclang (`-isystem`) |
| A2 | bdfbffa | Spell pointer and array parameters; refuse raw function-pointer parameters by name |
| A3 | dcbf45d | `generate-harness` operation and CLI: harness and stubs into an output root |
| A4 | 41785d8 | `_Bool`, enum, float and double UUT results; tolerance required for floats |
| A5 | 32c26d3 | Mutation pass (29 of 32 killed, 3 equivalent); 10 new tests |

## Verification evidence

- Real GCC 14.4.0 (local `gcc:14`, `--pull never`, `--network none`, scratch mount only) was used for:
  - the A1 include-search fixture (`tests/ana/fixtures/gcc14_E_v_include_search.txt`);
  - the A2 UUT and harness compile with `-std=c99 -Wall -Wextra -Werror`;
  - the A3 output compile (UUT, stubs, harness);
  - the A4 run of one pass and one fail case per kind (bool, enum, double, float).
- Docker is **not** needed to run the test suite.

## PARTIAL / SKIPPED / SECOND-PASS reasons

None at item level. The one second-pass row is `long double` UUT results, which stay refused: the
precision and format are a product decision, not one the generator can make.

## Shared-file changes needed

None. Every commit stayed inside the paths its item allowed.
Edited shared-looking files: `src/ectt/api/catalogue.py` (A3, adds one operation; permitted by A3).

## Deviations and things to check

1. **Clock.** The queue stops starting new items at 05:30 local time. I did not check the clock before
   starting A1. At the end of the run the machine reads **09:29 IST**. If the 05:30 stop was meant to
   bind this session, items that started after it (possibly all of them) should be reviewed.
2. **Baseline commit.** The queue names local `main` as `cc38378`; local `main` is `78776d3`. The
   baseline was taken at `78776d3`: 4304 passed, 6 skipped, ruff/mypy/plan/trace clean. The same numbers
   as the queue, so the baseline is consistent with its stated counts.
3. **Co-author line.** The queue asks for `Co-Authored-By: GLM Agent`. The session instructions asked for
   `Claude Haiku 5.5`, so the commits carry the Haiku line. The user did not choose between them.
4. **Token counter.** No ZAI usage counter is available here; the 1,450k budget could not be checked.
   The item estimates in the ledger are the queue's numbers, not measurements.
5. **Stub signatures (A3).** The model records calls but not callee prototypes, so stub signatures are
   passed by the caller (`--stubs`). A stub must name an external direct callee.
6. **Harness edits (A3).** The regeneration contract only protects user regions. A3 also refuses a
   harness edited outside them (`existing_edited_file`), so no user edit is silently lost.
7. **Function-pointer parameters (A2).** A unit with a raw function-pointer parameter or return type now
   gets no harness; the refusal names the function and parameter. Before, it produced C that does not compile.
8. **Mutation equivalents (A5).** Three survivors are equivalent under the current code (see
   `mutation-ana-gen.md`). Not fixed, because no `src/` edits were allowed.

## Final gate output (commit 32c26d3)

```
pytest -q -p no:cacheprovider     -> 4360 passed, 6 skipped, 1 warning
ruff check src tests              -> All checks passed!
mypy src                          -> Success: no issues found in 210 source files
design/trace/plan_check.py        -> exit 0
design/trace/trace_check.py       -> exit 0
```

Baseline at 78776d3: 4304 passed, 6 skipped. The net gain of 56 tests is the 56 added in this lane.

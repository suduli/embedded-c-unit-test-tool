# Mutation analysis — ectt.ana and ectt.gen, lane A (item A5)

Overnight lane A, 2026-12-05, branch `glm-night/20261204-a`. Scope: the code added by
A1 (system include probe), A2 (pointer and array spelling), A3 (`generate-harness`)
and A4 (bool, enum and float UUT results). Tests only: no `src/` edit was made.

## Method

- Hand-written mutants, one exact text replacement each (the target text must occur
  exactly once), applied to a **shadow copy** of the repository (`pyproject.toml`,
  `src/`, `tests/`, `tools/`) in a scratch directory outside the repo. The repo was never
  mutated.
- The shadow is a full mini-repo because `pyproject.toml` sets `pythonpath = ["src", "tools"]`,
  which pytest resolves from the repo root. An earlier attempt that only changed
  `PYTHONPATH` ran the repo's `src` and let the canary survive; that is why the
  canary is run first.
- Relevant test files run per mutant: `tests/ana/test_sysincludes.py`,
  `tests/gen/test_pointer_spelling.py`, `tests/gen/test_uut_results.py`,
  `tests/gen/test_uut_calls.py`, `tests/gen/test_harness.py`,
  `tests/gen/test_qualifiers.py`, `tests/gen/test_globals_exposure.py`,
  `tests/gen/test_compile_fixes.py`, `tests/cli/test_generate_harness.py`.
- **Canary:** `GENERATED_FILE_TOKEN` changed in the shadow; KILLED (2 tests fail),
  so the shadow is the code under test.
- A mutant is **KILLED** when at least one selected test fails.

## Results

- Mutants: 32 real + 1 canary. Killed: 29 + canary. Survived: 3, all judged equivalent
  (below). Not applied: 0.
- Survivors found on the first pass: 12. Ten new tests were added, in
  `tests/ana/test_sysincludes.py` (ignored line in list; `-isystem` suppresses header
  warnings where `-I` does not), `tests/gen/test_pointer_spelling.py` (2-D array
  parameter is the marker; raw function-pointer return refused),
  `tests/cli/test_generate_harness.py` (`--headers` included; stub pair must have two
  strings; summary is one sorted JSON document; external without a signature is
  `unstubbed`), and `tests/gen/test_uut_results.py` (backslash refused; full float block,
  so the absolute-difference step is pinned; one test had a literal escape bug, found and
  fixed in this pass). Nine of the twelve first-pass survivors are now killed. The
  tenth new test (sorted summary) pins an equivalent mutant, and the other three
  first-pass survivors are equivalent (see below).

## Mutant table

| Mutant | File (`src/ectt/…`) | Change | Result | Note |
|---|---|---|---|---|
| CANARY | gen/testbody.py | token `ectt-generated` -> `ectt-canary` | KILLED | proves the shadow copy is the code under test |
| A1-end-marker-ignored | ana/sysincludes.py | | KILLED |  |
| A1-ignored-line-not-skipped | ana/sysincludes.py | | KILLED |  |
| A1-order-reversed | ana/sysincludes.py | | KILLED |  |
| A1-nonzero-not-refused | ana/sysincludes.py | | KILLED |  |
| A1-empty-list-accepted | ana/sysincludes.py | | KILLED |  |
| A1-frontend-isystem-to-I | ana/frontend.py | | KILLED |  |
| A1-frontend-dirs-dropped | ana/frontend.py | | KILLED |  |
| A2-fnptr-pointer-not-followed | gen/harness.py | | KILLED |  |
| A2-fnptr-array-not-followed | gen/harness.py | | KILLED |  |
| A2-array-2d-not-marker | gen/harness.py | | KILLED |  |
| A2-pointer-spelling-dropped | gen/harness.py | | KILLED |  |
| A2-param-qualifiers-dropped | gen/harness.py | | KILLED |  |
| A2-tag-keyword-dropped | gen/harness.py | | KILLED |  |
| A2-return-fnptr-not-refused | gen/harness.py | | KILLED |  |
| A3-no-outside-region-check | gen/harness_run.py | | KILLED |  |
| A3-region-strip-noop | gen/harness_run.py | | SURVIVED | Equivalent under the current code: regenerate() always fills user regions, so stripping them before the comparison changes no outcome. Kept as defence in depth. |
| A3-stub-not-external-unchecked | gen/harness_run.py | | KILLED |  |
| A3-stub-edit-check-inverted | gen/harness_run.py | | KILLED |  |
| A3-unstubbed-empty | gen/harness_run.py | | KILLED |  |
| A3-unknown-unit-unchecked | gen/harness_run.py | | SURVIVED | Equivalent: external_direct_callees() calls _unit(), which raises unknown_unit before any write. |
| A3-stub-pair-len-loose | cli/generate_harness.py | | KILLED |  |
| A3-summary-unsorted | cli/generate_harness.py | | SURVIVED | Equivalent: the summary dict literal is already written in alphabetical key order, so sort_keys changes no bytes. The test guards the ordering contract. |
| A3-headers-not-passed | gen/harness_run.py | | KILLED |  |
| A4-bool-kind-dropped | gen/testbody.py | | KILLED |  |
| A4-enum-regex-loose | gen/testbody.py | | KILLED |  |
| A4-numeric-literal-loose | gen/testbody.py | | KILLED |  |
| A4-abs-dropped | gen/testbody.py | | KILLED |  |
| A4-tolerance-compare-strict | gen/testbody.py | | KILLED |  |
| A4-tolerance-on-int-allowed | gen/testbody.py | | KILLED |  |
| A4-float-tolerance-optional | gen/testbody.py | | KILLED |  |
| A4-backslash-guard-dropped | gen/testbody.py | | KILLED |  |
| A4-bool-compare-inverted | gen/testbody.py | | KILLED |  |

## Equivalent mutants (not killable without a behaviour change)

- **A3-region-strip-noop.** `regenerate()` always fills the user regions in its output,
  so the outside-region comparison is unchanged by stripping them. Kept as defence in depth.
- **A3-unknown-unit-unchecked.** `external_direct_callees()` calls `_unit()` and raises
  `unknown_unit`, so the explicit early check is redundant.
- **A3-summary-unsorted.** The summary dict literal is already in alphabetical key order.
  The test pins the contract, so a later reordering would be caught by the sorted-output test.

## Gaps this pass did not close

- Mutants were chosen by hand, not generated. Coverage of the operators is therefore only
  as broad as the list above.
- The mutation runner's restore step writes LF line endings, so the shadow copy differs
  from the repo by line endings only. The repo was never touched, and `git status` shows
  only the test files this lane changed.

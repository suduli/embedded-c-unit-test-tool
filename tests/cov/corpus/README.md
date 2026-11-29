# Known-answer MC/DC corpus (TOOL-COV-210)

Small C cases with HAND-COMPUTED expected MC/DC results, written **before**
any GCC output is captured. Captured cases are compared against real GCC
14.4.0 output through `ectt.cov.mcdc.measure_mcdc`. When a capture
disagrees with the expectation, the disagreement is a finding to explain -
never an expectation to edit just to match.

Layout:

- `cases/<case>.c` - the C source (one decision per function, calls in `main`).
- `expected/<case>.json` - the hand-computed expectation: per condition,
  `seen_true` / `seen_false` (as written, after the polarity restore) with
  the witness rationale in `why`, plus totals and a case `notes` field.
- captures live in `tests/cov/fixtures/gcc14-corpus/<case>.gcov.json`.

Case registry and what each category needs:

| category | case | state |
|---|---|---|
| `a && b` independence matrix (complete) | `matrix` | pending capture |
| nested decision, full independence | `nested_full` | pending capture |
| coupled operands (one variable, two positions) | `coupled` | pending capture |
| masking vs unique-cause divergence | `divergent` | pending capture |
| side-effecting operand not evaluated | `mcdc` (side) | captured |
| macro condition | `mcdc` (macro) | captured |
| constant decision | `mcdc` (constant) | captured |
| repeated operand, partial matrices, never-called function | `mcdc` (repeated/and2/nested/unused) | captured |

## How a capture is taken

Captured 2026-11-27 with the official `gcc:14` container image, no network
(see `tests/cov/fixtures/gcc14/README.md`):

    gcc --coverage -fcondition-coverage -O0 -c NAME.c -o NAME.o
    gcc --coverage NAME.o -o NAME && ./NAME
    gcov --conditions -b --json-format NAME.o

The decompressed `.gcov.json` is committed re-indented with sorted keys.
Then, in `expected/<case>.json`: set `"capture": "captured"`, add
`"fixture": "tests/cov/fixtures/gcc14-corpus/<case>.gcov.json"`, and move
the case name into the captured set in `tests/cov/test_mcdc_corpus.py`.
The comparison then runs through `measure_mcdc` on every test run without
needing Docker.

## Facts the expectations rely on (observed, not documented by GCC)

- A condition record's `count` is two outcomes per condition; 64 conditions
  are measured, 65 give no records (`-Wcoverage-too-many-conditions`).
- `seen_true` / `seen_false` mean the condition was SHOWN TO DECIDE the
  outcome with that value; False never means it never had that value.
- GCC reports conditions under an odd number of `!` inverted; `ectt.cov`
  undoes this with the analyzer's `negated` flag.
- GCC attributes independence per node (per sub-expression), not only at
  the decision level - a condition can be credited when its sub-expression's
  value flips even though the decision outcome does not (the `divergent`
  case writes down where this diverges from unique-cause MC/DC).

## Still open (needs the gcc:14 container)

- Captures for `matrix`, `nested_full`, `coupled`, `divergent` at -O0.
- Every case at -O2: report any difference in condition direction or record
  placement (only -O0 has been checked so far).

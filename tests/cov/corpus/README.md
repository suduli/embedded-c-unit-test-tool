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
| `a && b` independence matrix (complete) | `matrix` | captured |
| nested decision, full independence | `nested_full` | captured |
| coupled operands (one variable, two positions) | `coupled` | captured |
| masking vs unique-cause divergence | `divergent` | captured |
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
- GCC can credit a condition although flipping it would not change the
  decision outcome, when the operand that would compensate was not evaluated
  (`divergent`: `b` in `(1,1)`). It does **not** credit it when that operand
  was evaluated (`coupled`, finding 1).

## Captures of 2026-11-29 (GCC 14.4.0, `--pull never --network none`)

`matrix`, `nested_full`, `coupled` and `divergent` at -O0 are in
`tests/cov/fixtures/gcc14-corpus/`. The `notes` texts in `expected/` were
written before the captures and are left as written; "capture pending" in them
is history. `matrix`, `nested_full` and `mcdc` match the hand computation.

### Findings (expected values unchanged, strict xfail)

1. **`coupled`**: expected `a` shown false by `(0,1,1)` (7 of 8); GCC records
   6 of 8. There `a && b` is false only because of `a`, but `b && c` was
   evaluated true, so the `||` masks its whole left operand. The expectation
   assumed credit at sub-expression level regardless of the other operand.
2. **`divergent`**: expected the second arm "never evaluated" (3 of 8); GCC
   records 4 of 8. The expectation is wrong about the execution: in `(0,1)`
   the first arm is false, so the second arm is evaluated, and its `a = 0`
   decides it false.

### -O2

Same commands with `-O2` (`fixtures/gcc14-corpus/O2/`, all five cases): the
`static` functions are folded into `main` and **no condition record exists**;
`measure_mcdc` reports `unmeasured` / `no_condition_data`.

With the functions kept as real, external functions
(`-O2 '-Dstatic=__attribute__((noipa))'`, sources unchanged,
`fixtures/gcc14-corpus/O2-noipa/`) records exist but **do not describe the
source decision**: conditions are merged.

| decision | -O0 conditions (outcomes shown) | -O2 record (outcomes shown) |
|---|---|---|
| `a && b` (`matrix`) | 2 (4 of 4) | 1 (2 of 2) |
| `a && (b \|\| c)` (`nested_full`) | 3 (6 of 6) | 2 (4 of 4) |
| `coupled` | 4 (6 of 8) | 2 (4 of 4) |
| `divergent` | 4 (4 of 8) | 1 (2 of 2) |
| `mcdc.c`, whole file | 30 outcomes, 12 shown | 14 outcomes, 10 shown |

Where records exist they stay on the same source lines; the never-called
`unused` has none at `-O2`. A merged record matches no source decision, so its
directions are unknown and the source decision is listed `no_condition_record`.
The one decision that is not merged, `side` (`a && bump(n)`, whose second
operand has a side effect), keeps two conditions with the same directions as at
`-O0`.

**Open, for the owner:** `measure_mcdc` still counts such unmatched records in
`covered` / `total` (documented behaviour), so `matrix` reads "measured, 2 of
2" and would meet a 100 % `mcdc` minimum, with `complete` false. This is the
"measured but incomplete" question in `SECOND_PASS_B.md` (2026-11-27 run) and
is not decided here. The tool's own build plan compiles at `-O0`; the exposure
is coverage data from an optimised build supplied by the caller.

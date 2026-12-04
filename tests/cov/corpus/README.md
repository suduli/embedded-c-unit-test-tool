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
  was evaluated and decided the outcome itself (`coupled`: `a` in `(0,1,1)`,
  where arm 2 evaluated true). The full rule is stated in "Settled
  disagreements" below.

## Captures of 2026-11-29 (GCC 14.4.0, `--pull never --network none`)

`matrix`, `nested_full`, `coupled` and `divergent` at -O0 are in
`tests/cov/fixtures/gcc14-corpus/`. The `notes` texts in `expected/` were
written before the captures; "capture pending" in them is history.
`matrix`, `nested_full` and `mcdc` match the hand computation; `coupled` and
`divergent` initially disagreed, were re-derived by hand (below), corrected,
and now match — their old values and the errors are kept in the JSON `notes`
and in "Settled disagreements" here.

### Settled disagreements (re-derived by hand, 2026-11-29; xfails removed)

Both findings were re-derived step by step from the masking rules. In BOTH
cases the HAND VALUE was wrong and GCC matches masking MC/DC; the
expectations were corrected and the strict xfails removed. Nothing was
changed to match GCC without a derivation.

The attribution rule the committed records support, stated in full so the
next expectation can be derived without guessing:

- A node's value **propagates** toward the decision outcome unless masked:
  in `X || Y` with Y evaluated and TRUE, X is masked (the outcome is Y's
  true whatever X is); in `X && Y` with Y evaluated and FALSE, X is masked.
  An operand that was never evaluated masks nothing.
- Within a node whose value propagated, every **evaluated** condition whose
  value EQUALS the node's value is credited with that value for this run
  (true-valued conditions in a true node, false-valued conditions in a
  false node). A condition whose value differs from the node's value, and a
  condition that was not evaluated, are credited nothing by this run.

#### `coupled`, step by step — calls (1,1,0)->1, (0,1,1)->1, (1,0,1)->0

1. `(1,1,0)`: arm 1 `(a && b)` = T, arm 2 not evaluated -> arm 1's T is the
   outcome. Credits: a=t, b@1=t.
2. `(0,1,1)`: arm 1 short-circuits at a=F -> arm 1 reads F; arm 2 `(b && c)`
   evaluates TRUE -> the `||` right operand is true, so arm 1's F is
   MASKED: nothing inside arm 1 is credited, in particular NOT a=f. Arm 2's
   T propagates: b@2=t, c=t.
3. `(1,0,1)`: arm 1 `(1 && 0)` = F with b@1 terminating; arm 2
   short-circuits at b@2=F -> arm 2 F; outcome 0. The right operand
   evaluated FALSE (not true), so arm 1's F propagates: b@1=f; a=T supports
   nothing in a false node. Arm 2's F propagates: b@2=f. c not evaluated.

Corrected: a=(T,F) [was (T,T)], b@1=(T,T), b@2=(T,T), c=(T,F); covered 6
[was 7]. GCC's record: `not_covered_false=[0,3]`, covered 6 — exact match.
**Why the hand value was wrong:** the original `why` credited a=f because
flipping `a` flips arm 1's value. True at the arm — but arm 1 was masked at
the `||` by arm 2's true, so the flip never reached the outcome. Masking
MC/DC credits what decides the OUTCOME; a's falsity in `(0,1,1)` decided
nothing.

#### `divergent`, step by step — calls (1,1)->1, (0,1)->0

1. `(1,1)`: arm 1 `(a && b)` = T with b@1 terminating; arm 2 not evaluated
   -> arm 1's T is the outcome. Credits: a@0=t, b@1=t. The b@1=t credit is
   the documented masking-versus-unique-cause divergence (flipping b flips
   arm 1's value; the outcome stays 1 because the unevaluated arm 2 would
   read true). It stands unchanged.
2. `(0,1)`: arm 1 short-circuits at a=F -> arm 1 F. **Arm 2 IS evaluated**
   — the original expectation's "arm 2 is short-circuited in every call
   made" is factually wrong: with arm 1 false the `||` must evaluate arm 2.
   `(0 && !1)` short-circuits at a@2=F (b@3 not evaluated) -> arm 2 F;
   outcome 0. Arm 1's F propagates (the right operand evaluated FALSE, not
   true): a@0=f. Arm 2's F propagates: a@2=f. b@3 not evaluated.

Corrected: a@0=(T,T), b@1=(T,F), a@2=(F,T) [was (F,F)], b@3=(F,F); covered
4 [was 3]. GCC's record: `not_covered_true=[2,3]`, `not_covered_false=[1,3]`,
covered 4 — exact match. **Why the hand value was wrong:** the execution
claim was wrong (arm 2 runs in `(0,1)`), and with that corrected, arm 2's
false-propagating node credits a@2=f.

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

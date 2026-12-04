<!--
SPDX-License-Identifier: Apache-2.0
-->

# DRAFT: MC/DC — what ectt measures and what it does not

> **Status: DRAFT** - authored by the lane B run of 2026-11-27/28 (WP-REP-04,
> WP-COV-10); refreshed 2026-11-29 against the captured corpus and the -O2
> study. This page describes only what exists in the code today; anything
> planned is marked **not yet available**. The final wording is the owner's
> decision. This page makes **no** claim about any certification standard or
> authority accepting masking MC/DC; whether they do was not checked and is
> the owner's to verify.

MC/DC (modified condition/decision coverage) asks, for every decision in the
code, that every condition of that decision was **shown to decide the
decision's outcome** — each condition independently, with both values. ectt
measures MC/DC from GCC's condition records (`gcc -fcondition-coverage`,
read from `gcov --json-format` output); it does not compute MC/DC itself and
it does not invent results the compiler did not record.

## Form: masking, not unique-cause

There are two established ways to define "shown to decide", and they are not
the same. ectt reports GCC's form, **masking MC/DC**, and says so on every
result and in every report that carries MC/DC data (`form: masking`,
`mechanism: gcc -fcondition-coverage`, plus the compiler version).

- **Unique-cause MC/DC** demands, per condition, two executions in which
  *only that condition* changes and the **decision outcome** flips with it.
- **Masking MC/DC** allows the other conditions to be held at values that
  mask them. GCC's implementation can credit a condition when the value of
  its *sub-expression* flips although the operand that would compensate was
  never evaluated; when that operand was evaluated, it masks the condition
  and GCC gives no credit (corpus case `coupled.c`).

## The case that shows the difference

The corpus case `tests/cov/corpus/cases/divergent.c` (expectation and full
write-up in `tests/cov/corpus/expected/divergent.json`) decides on
`(a && b) || (a && !b)`. That decision's outcome equals `a`: whatever `b`
does, the outcome stays with `a`, because when the first arm loses `b` the
second arm gains it.

- Under **unique-cause** MC/DC, `b` can never be covered: no two executions
  exist in which only `b` changes and the outcome flips. Unique-cause MC/DC
  has no test set for this decision beyond `a`'s witnesses.
- Under **masking** MC/DC as GCC implements it, calling with `(1, 1)` credits
  `b` as shown true: flipping `b` flips the value of the sub-expression
  `a && b` from true to false, and the other operand of the outer `||` is at
  its masking value (`a && !b` reads true), so the decision outcome does not
  move.

Real GCC 14.4.0 output shows exactly that credit: in
`tests/cov/fixtures/gcc14/mcdc.gcov.json`, the `repeated` decision's record
lists condition index 1 (`b`) in neither `not_covered_true` nor
`not_covered_false` — it was shown true, although the decision outcome never
flipped on `b` alone. The corpus pins the same behaviour standalone in
`divergent.c`.

## How to read a condition status

Every measured condition is reported with two directions, **as the condition
is written in the source** (GCC reports conditions under an odd number of
`!` inverted; ectt undoes that using the analyzer's `negated` flag):

| word | meaning |
|---|---|
| `shown` | an execution showed this condition deciding the outcome with this value |
| `not shown` | no execution showed this condition deciding the outcome with this value |
| `unknown` | the record does not say (GCC may swap a ternary's arms; an unnamed record has no direction) |

`not shown` never means the condition *never had* that value — it may have
had it many times and been masked every time. The page says what the records
establish and nothing more.

## What is measured, and what is not

- A decision with a condition record is measured per condition; the record's
  `count` is two outcomes per condition.
- A decision GCC recorded nothing for is **unmeasured with a reason**:
  `constant_decision` (every condition is constant, e.g. `if (0)`),
  `no_condition_record`, `ambiguous_record`, or `over_condition_limit`.
  GCC measures up to 64 conditions; at 65 it gives up
  (`-Wcoverage-too-many-conditions`) and the decision reads unmeasured.
- A build without `-fcondition-coverage`, or a compiler that cannot do it,
  measures nothing: the result is unmeasured with the reason.
- A `switch` produces no condition record; an `if` inside a case does. A
  ternary nested inside a condition is flattened by GCC into ONE record with
  the enclosing decision's conditions, which then matches no source decision
  and reads with unknown directions (pinned in `tests/cov/test_gcc14_shapes2.py`).

## How a credit is decided (settled 2026-11-29)

The captured corpus settled how GCC attributes credit. A node's value
**propagates** toward the decision outcome unless it is masked: in `X || Y`
with Y evaluated and true, X is masked; in `X && Y` with Y evaluated and
false, X is masked. Within a propagating node, every **evaluated** condition
whose value equals the node's value is credited with that value; conditions
whose value differs, and conditions that were not evaluated, are credited
nothing. The step-by-step derivations, including the two corpus
disagreements this settled, are in `tests/cov/corpus/README.md`
("Settled disagreements").

## Thresholds

A project may configure an exact-fraction `mcdc` minimum in its
`coverage_thresholds` section. The metric evaluates like every other metric
when measured data exists. When MC/DC is unavailable or unmeasured there is
no total, so a configured `mcdc` minimum **fails the run** unless the
project lists `mcdc` in `allow_not_applicable` — missing MC/DC data never
silently passes a required minimum.

## What ectt does not claim

- ectt measures **masking** MC/DC only. No ectt report claims unique-cause
  MC/DC; the certification report names it explicitly as not claimed.
- MC/DC is claimed (certification claim `mcdc_measured`) only when a measured
  MC/DC result is supplied. An absent or unmeasured result is listed under
  `not_claimed` with its reason.
- This page and the reports make **no** statement about whether any
  certification standard or authority accepts masking MC/DC. That is
  unchecked and is the owner's to establish.

## Not yet available

- The owner decision on how incomplete -O2 MC/DC counts are treated. What is
  pinned (2026-11-29, `tests/cov/test_gcc14_o2_polarity.py` and
  `docs/proposals/mcdc-O2-DRAFT.md`): at `-O2` the value decisions
  (`return !(a && b)` and friends) lose their records entirely; surviving
  records merge into 1-2 condition records on the same line; merged records
  match no source decision, so no direction is ever claimed for a source
  decision at -O2 - the data is lost, never invented. Merged outcomes still
  count in the totals, so the figure can be higher than the source-level one.
- MC/DC detail in the PDF and plain-text reports (today: HTML report and the
  certification report's JSON).
- Wiring the MC/DC section into the CLI's HTML invocation (the renderer
  accepts an `mcdc` result; callers do not pass one yet).

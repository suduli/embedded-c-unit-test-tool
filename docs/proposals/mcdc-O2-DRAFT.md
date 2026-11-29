# DRAFT: MC/DC condition records at -O2 — findings and options

> **Status: DRAFT** — lane B study, 2026-11-29 (overnight-20261129 item B2).
> No product behaviour was changed; the observations are pinned by tests
> (`tests/cov/test_gcc14_o2_polarity.py`, plus the corpus -O2 pins in
> `tests/cov/test_mcdc_corpus.py`). The decision on how incomplete -O2 MC/DC
> counts are treated is the owner's and is NOT made here.

## What was captured (GCC 14.4.0, `gcc:14` container, no network)

| capture | place | commands |
|---|---|---|
| corpus cases at -O2 plain and -O2 with statics kept (`-Dstatic=__attribute__((noipa))`) | `tests/cov/fixtures/gcc14-corpus/{O2,O2-noipa}/` | corpus/README.md (owner, 2026-11-29) |
| polarity1/2 at -O2 plain, and again with `-fno-inline` | `tests/cov/fixtures/gcc14-o2/{,no-inline/}` | gcc14-o2/README.md |
| polarity-var (the polarity shapes with **volatile** arguments) at -O0 and -O2 | `tests/cov/fixtures/gcc14-o2/polarity-var-*.gcov.json` | gcc14-o2/README.md |

## Findings

1. **Decisions vanish at -O2, in two ways.** Static functions fold into
   `main` and their records disappear entirely (corpus -O2 plain). Value
   decisions — the top-of-value `&&` / `||` records such as
   `return !(a && b)` — lose their records whenever the body survives, with
   constant **and** with volatile arguments; they cannot be recovered by
   `-fno-inline`.
2. **Surviving records merge, never move.** Every multi-condition decision
   becomes a 1–2 condition record on the SAME source line. No line move was
   observed in any capture. The merged predicate is the optimiser's rewritten
   condition and matches no source decision.
3. **The merged records show nothing for single-call programs** — every
   outcome of every merged condition is not-covered at -O2, with constant
   arguments and with volatile ones (so it is not call-site constant
   propagation), and identically under `-fno-inline` (so it is not inlining).
   The corpus's -O2 records with functions kept DID show outcomes
   (`matrix`: 2 of 2) — those functions have several call sites; the precise
   trigger for zero-shown versus shown is not established here.
4. **No direction is ever claimed for a source decision at -O2.** Through
   `measure_mcdc`: the 1-condition source decisions still match a record, but
   it shows nothing (both directions read "not shown"; a negated ternary
   stays unknown); merged records match no source decision and read unknown;
   vanished decisions are `no_condition_record`. The result is `measured`
   with `complete=False`. -O2 loses data; it does not invent it.
5. **`-fno-inline` changes nothing** for the polarity shape; the corpus
   needed `-Dstatic=noipa` only because its functions are `static` and would
   otherwise fold into `main`.
6. **The exposure.** `covered` / `total` still evaluate over merged records
   (documented behaviour), so an optimised build can produce a passing `mcdc`
   threshold figure — e.g. the corpus `matrix` at -O2 with functions kept
   reads "2 of 2" — while `complete` is false. A threshold pass alone does
   not see completeness today.

## Options for the owner (not decided here)

- **A. -O0 only for MC/DC claims.** Certification and the `mcdc_measured`
  claim accept MC/DC data only when the build plan recorded -O0 (the tool's
  own build plan compiles -O0). Optimised-build condition data stays visible
  in reports but never supports a claim. Simplest, matches DO-178-style
  expectations; costs nothing while the tool controls the build.
- **B. Exclude unmatched records from the mcdc totals.** Records that match
  no source decision (merged/vanished evidence) stop contributing to
  `covered` / `total`; the mcdc metric then reflects source decisions only.
  Changes metric semantics and the bytes of already-published figures.
- **C. Record the optimisation level as evidence and fail closed.** Each
  capture carries its build evidence; an `mcdc` claim or threshold from data
  not recorded at -O0 is refused with a named reason. Strongest guarantee,
  most plumbing (the evidence must travel with the gcov document).
- **D. Status quo.** Thresholds keep evaluating covered/total; `complete`
  states the gap; consumers must check it. Cheapest, and the exposure in
  finding 6 stays.

A and B compose (B narrows what A accepts); C subsumes both. Any option that
filters records changes published figures and belongs with a format-version
bump.

## Not done here

- The precise trigger for zero-shown versus shown merged records (finding 3)
  is not established; it needs a purpose-built multi-call-site variant.
- `-O0` remains the only level where directions are trustworthy; no -O1/-O3
  captures were taken.
- Whether reports should *label* optimised-build coverage data differently is
  part of the same owner decision and was not implemented.

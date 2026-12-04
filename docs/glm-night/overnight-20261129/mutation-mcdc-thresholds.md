# Mutation battery — MC/DC thresholds and report code (B5, 2026-11-29)

Tests only; no src/ edits land. Runner:
`docs/glm-night/overnight-20261129/mutation_runner_mcdc_thresholds.py`
(mechanism copied from the 20261127 lane A runner, original untouched): each
mutant is a hand-written find/replace applied to a TEMP COPY of `src/`, and
the package's own suite (`tests/cov`, `tests/rep` or `tests/prj`) runs
against the copy — a mutant is KILLED when any test fails or errors, with an
unmutated baseline check per suite.

## Shadow mechanism (two defects found and fixed while building)

The first two runs killed nothing because the shadow never loaded:

1. pytest's `pythonpath` ini value of type `paths` does not split the
   comma-separated `-o pythonpath=shadow,tools` the way lane A's runner
   assumed — the override became one bogus path and the real `src` (from
   pyproject's own `pythonpath = ["src", "tools"]`) still won;
2. clearing the ini is required as well: with the ini intact, pyproject's
   `src` entry is re-inserted at sys.path front, ahead of `PYTHONPATH`.

Working mechanism: `-o pythonpath=` plus `PYTHONPATH=shadow;tools` (CPython
places `PYTHONPATH` ahead of the site-packages editable `.pth`'s src entry).
A canary mutant (module-level `raise`) was used to prove the shadow loads
before trusting any verdict.

## Mutants and outcomes

| id | contract | seeded fault | judge | verdict |
|---|---|---|---|---|
| COV-TH-1 | the mcdc metric is a threshold metric | "mcdc" dropped from THRESHOLD_METRICS | tests/cov | KILLED |
| COV-TH-2 | no-data refuses instead of computing | the None/zero-total branch is skipped | tests/cov | KILLED |
| COV-TH-3 | minimums stay in 0..1 | the upper range check is dropped | tests/cov | KILLED |
| COV-MC-1 | an unmeasured result fabricates no total | `mcdc_totals` returns a fabricated 0/4 | tests/cov | KILLED |
| COV-MC-2 | the polarity restore | the swap under `negated` is dropped | tests/cov | KILLED |
| COV-MC-3 | a negated ternary stays unknown | the arm-swap rule is dropped | tests/cov | KILLED |
| COV-MERGE-1 | condition presence intersects | `&` replaced by `\|` | tests/cov | KILLED |
| REP-H-1 | direction wording never says "never" | False worded "never true" | tests/rep | KILLED |
| REP-H-2 | unmeasured decisions are surfaced | the section drops them | tests/rep | KILLED |
| REP-C-1 | mcdc_measured needs measured data | the status check is dropped | tests/rep | KILLED |
| REP-C-2 | unique-cause is never claimed | the fixed wording reads "claimed" | tests/rep | KILLED |
| REP-M-1 | identifiers refuse lone surrogates | `_id` skips the refusal | tests/rep | KILLED |
| PRJ-TH-1 | float minimums are refused | the refusal is skipped | tests/prj | KILLED |
| PRJ-TH-2 | only known metrics configure | every metric is refused | tests/prj | KILLED |

**14/14 killed, 0 survivors — no new tests owed.** The existing suites
(`tests/cov/test_thresholds.py`, `tests/cov/test_mcdc.py`,
`tests/cov/test_mcdc_corpus.py`, `tests/cov/test_mcdc_mutation.py`,
`tests/rep/test_html_mcdc.py`, `tests/rep/test_certification.py`,
`tests/rep/test_output_robustness.py`, `tests/prj/test_threshold_config.py`)
already cover every contract this battery attacks.

## Notes

- PRJ-TH-2's find string needed two lines of context: the single
  `if metric not in THRESHOLD_METRICS:` line appears twice (metrics loop and
  allow_not_applicable loop).
- The battery judged each mutant by its own package's suite; cross-package
  damage (e.g. a cov change breaking tests/prj) is caught by the full gate,
  which runs on every landing anyway.

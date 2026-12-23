# Verification Analysis Note — WP-COV-10 (Unique-Cause MC/DC Support or Documented Gap)

Analysis evidence for the requirement PLAN-001 §5.5 allocates to WP-COV-10, read at commit `9a45e2a`.
SRS-001 gives it the verification method *T* (test). **Result: PARTIAL.** Unique-cause MC/DC is **not**
implemented; the package takes the "document the gap" alternative (owner answer of 2026-11-27, SRS-001 §27 q2).

| Requirement ID | Summary Statement | Status | Implementation Reference | Argument and test evidence |
|---|---|---|---|---|
| **TOOL-COV-090** | Support unique-cause MC/DC, or document the precise gap between the supported form and unique-cause MC/DC | **PARTIAL** | `docs/user/mcdc.md` (DRAFT), `tests/cov/corpus/` (`divergent`, `coupled`, `README.md`), `src/ectt/rep/certification.py` | **The gap:** the page states the two definitions and shows `(a && b) \|\| (a && !b)`, where GCC credits `b` although `b` alone can never change the outcome. The corpus pins that behaviour against real GCC 14.4.0 output: `tests/cov/test_mcdc_corpus.py::test_a_new_capture_is_compared_through_measure_mcdc`, `::test_the_disagreeing_captures_read_what_gcc_recorded`, `::test_the_mcdc_case_matches_the_real_gcc14_output`.<br><br>**No unique-cause claim:** `tests/rep/test_certification.py::test_mcdc_is_claimed_only_from_measured_data` (the report's unique-cause field reads "not claimed"), `::test_unique_cause_is_never_claimed_even_with_measured_data`; form and mechanism in HTML: `tests/rep/test_html_mcdc.py::test_the_mcdc_section_states_form_mechanism_and_per_condition_detail`.<br><br>**Why PARTIAL:** the document is still a draft awaiting the owner's wording, one sentence of its worked example is ambiguous (below), and no test checks the document's content. |

`WP-REP-04-analysis.md` is the earlier joint note for the same page and report work.

## Exit criterion mapping

PLAN-001 §5.4 records **no package-specific exit criterion** for WP-COV-10. The package is judged against its
§5.5 requirement.

| Criterion element | Evidence | Status |
|---|---|---|
| Unique-cause supported | not implemented | NOT MET (the requirement allows the alternative) |
| Precise gap documented | `docs/user/mcdc.md` | **PARTIAL** — draft, with the open points below |
| Verified by test (method *T*) | the tests above verify the behaviour the page describes, not the page | **PARTIAL** |
| Full gate green | not run for this note | not checked |

## Open points in `docs/user/mcdc.md`

- "The case that shows the difference" says that in the call `(1, 1)` the other operand of the outer `||` "is at
  its masking value (`a && !b` reads true)". The sentence does not say which state it means. In the actual call
  `a && !b` is false and is not evaluated, because `a && b` is already true; it reads true only after `b` is
  flipped. It should say so.
- "Not yet available" says no caller passes an MC/DC result to the HTML renderer. `coverage-run --html` does
  (`src/ectt/cli/coverage_run.py`, `tests/cli/test_coverage_run.py::test_the_html_report_carries_the_per_decision_mcdc_detail`).

## Test run

Windows 11, Python 3.11.13, 2026-12-24, clean worktree at `9a45e2a`: **88 passed, 0 skipped** —
`tests/cov/test_mcdc_corpus.py` (27), `tests/rep/test_certification.py` (51),
`tests/cov/test_gcc14_o2_polarity.py` (10). The cited HTML and `coverage-run` tests passed in their files' runs
(`tests/rep/test_html_mcdc.py` 7, `tests/cli/test_coverage_run.py` 14).

## Honest limits

- The comparison uses committed GCC 14.4.0 captures; no MC/DC was compiled in these runs.
- GCC's crediting rule is inferred from a small corpus, not from GCC documentation.
- The page gives one example of the divergence; it does not enumerate every class of decision where the two forms
  differ, so "precise" is a judgement for the reviewer.
- Whether any certification authority accepts masking MC/DC has not been checked.

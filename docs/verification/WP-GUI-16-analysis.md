# Verification Analysis Note — WP-GUI-16 (MC/DC per-condition detail view)

Analysis evidence for TOOL-UIX-260. Status: **implemented**, with the limits listed below. Work item: #139.

## Acceptance criteria

PLAN-001 records none for this package; these are taken from TOOL-UIX-260, TOOL-COV-070 and TOOL-COV-080. Tests are
in `tests/gui/test_mcdc_detail.py` unless named otherwise.

| # | criterion | evidence |
|---|---|---|
| 1 | Each partly covered decision lists, per condition, which outcomes are not shown | `test_only_partly_covered_decisions_are_listed_with_each_outcome_as_a_word` (real GCC 14 data) |
| 2 | Reached from the Coverage tab, from the unit's own run | `test_from_the_coverage_tab_the_last_run_shows_what_is_left_to_test` (real GCC 14) |
| 3 | An unknown direction is never shown as unexercised | `test_without_an_analysis_the_direction_is_unknown_not_unexercised` |
| 4 | Decisions without a record, and an unmeasured unit, say why | `test_a_decision_without_a_record_is_listed_with_its_reason`, `test_an_unmeasured_unit_says_why`, `test_without_coverage_the_detail_says_why` |
| 5 | Decision texts are read whatever directory `analyze` ran in | `tests/ana/test_decisions.py::test_a_relative_source_path_keeps_its_texts_wherever_analyze_is_run` |

## Limits

- The work plan also names independence pairs. The engine has none: GCC's condition records give per-condition
  outcomes and no test vectors. The requirement does not ask for pairs.
- The detail is of the newest published coverage document (one run), not the merge of all runs that the line table
  and the tree show.
- An analysis made before the decision-text fix, or cached from it, has empty texts until the unit is analysed afresh
  (a changed file, or the cache removed).
- An analysis older than the source is flagged by file time only; contents are not compared.
- Rendered offscreen only; not driven by hand.

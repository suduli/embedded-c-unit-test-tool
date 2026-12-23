# Verification Analysis Note — WP-GUI-08 (Coverage Summary, Annotation and Basic HTML Report Launch)

Analysis evidence for the requirements PLAN-001 §5.5 allocates to WP-GUI-08, read at commit `9a45e2a`.
SRS-001 gives both the verification method *T* (test). **Result: PARTIAL.**

| Requirement ID | Summary Statement | Status | Implementation Reference | Argument and test evidence |
|---|---|---|---|---|
| **TOOL-UIX-250** | Annotated source with per-line coverage status distinguishing covered, uncovered, partially covered and justified-by-analysis | **PARTIAL** | `src/ectt/cli/coverage_annotate.py`, `src/ectt/rep/tree.py` (`unit_annotation`), `src/ectt/gui/coverage.py`, `src/ectt/gui/coveragepanel.py` | **Met:** covered, partial and uncovered per line, with stale and missing-source cases: `tests/rep/test_unit_annotation.py::test_the_status_lines_agree_with_the_tree_counts`, `::test_a_line_one_run_left_partly_unexecuted_is_partial`, `::test_coverage_older_than_the_source_gives_no_lines_and_says_stale`, `::test_a_missing_source_gives_no_lines_and_says_so`; `tests/gui/test_coverage_panel.py::test_the_panel_shows_the_engine_lines_and_their_status_as_words`.<br><br>**NOT MET:** the Coverage tab shows line number, count and status only. It shows **no source text**, so it is not annotated source.<br><br>**NOT MET:** neither `unit_annotation` nor `coverage-run` passes any justification to `annotate_coverage`, so no window path produces `justified` (the ledger is WP-COV-09). `tests/gui/test_coverage_panel.py::test_a_justified_line_is_shown_with_its_word` feeds a hand-made answer and verifies only the display of the word. |
| **TOOL-UIX-280** | Coverage summarized by project, environment, unit and function, with drill-down between levels | met, with the limits below | `src/ectt/rep/tree.py` (`build_tree`, `_aggregate`), `src/ectt/gui/treepanel.py` (`_coverage`, tree view) | Provided by the Tree tab, not the Coverage tab. Figures: `tests/rep/test_tree.py::test_coverage_is_summed_lines_not_an_average_and_no_data_is_not_zero` (project and function lines), `tests/rep/test_unit_annotation.py::test_the_status_lines_agree_with_the_tree_counts` (unit lines), `tests/rep/test_tree.py::test_branch_function_metrics_merge_and_aggregate_without_duplicate_denominators` (branch and function metrics at project, environment, unit).<br><br>Display: `tests/gui/test_tree_model.py::test_tree_formats_each_metric_and_missing_denominators`. Levels in the window: `tests/gui/test_window.py::test_the_tree_tab_shows_filters_runs_and_reports`. |

"Basic HTML report launch" (package title): the tab opens an **existing** report in the system browser.
`tests/gui/test_coverage_panel.py::test_an_existing_report_is_opened_in_the_system_browser`,
`::test_a_missing_report_is_reported_and_nothing_is_opened`.

## Exit criterion mapping

PLAN-001 §5.4 records **no package-specific exit criterion** for WP-GUI-08. The package is judged against its
§5.5 requirements.

| Criterion element | Evidence | Status |
|---|---|---|
| TOOL-UIX-250 verified by test | row above | **PARTIAL** — no source text, no justified status |
| TOOL-UIX-280 verified by test | row above | met, with the limits below |
| Full gate green | not run for this note | not checked |

## Test run

Windows 11, Python 3.11.13, `QT_QPA_PLATFORM=offscreen`, 2026-12-24.

- Clean worktree at `9a45e2a`: **70 passed, 0 skipped** — `tests/gui/test_coverage_panel.py` (10),
  `tests/rep/test_unit_annotation.py` (8), `tests/rep/test_tree.py` (40), `tests/cli/test_project_tree.py` (12).
- `tests/gui/test_tree_model.py`: **11 passed**, clean export of `9a45e2a`.
- The window test cited from `tests/gui/test_window.py` passed in that file's run (25 passed).

## Honest limits

- The HTML report is not generated from the window; the launch is tested with the browser call replaced.
- The annotation takes its lines from gcov documents; no cited GUI test compiles and measures real code.
- Where a line belongs to functions under different names in different runs, the later document's name wins.
- No cited test asserts an environment-level **line** figure.
- Branch and function metrics are set on units and summed upward, never on function nodes: at function level only
  line coverage is shown.
- A unit present in more than one environment contributes to the project total once per environment.
- No cited test expands the tree level by level and reads the coverage cells: figures are verified in the engine
  and cell formatting separately.
- Run on Windows only; no person operated the window for this note.

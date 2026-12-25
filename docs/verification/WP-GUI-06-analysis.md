# Verification Analysis Note — WP-GUI-06 (Execution Control and Per-Test Result Presentation)

Analysis evidence for the requirements PLAN-001 §5.5 allocates to WP-GUI-06, read at commit `9a45e2a`.
SRS-001 gives both the verification method *T* (test).

| Requirement ID | Summary Statement | Status | Implementation Reference | Argument and test evidence |
|---|---|---|---|---|
| **TOOL-UIX-210** | Execute a selection of tests with visible progress and the ability to cancel a run | met, with the limits below | `src/ectt/gui/treepanel.py` (`run`, `start`, `cancel`, `stop`), `src/ectt/gui/treemodel.py` (`plan_runs`), `src/ectt/gui/results.py` (`RunProgress`), `src/ectt/cli/build_run.py` (`--progress`), `src/ectt/exh/runner.py` | Selection (which rows are selected and what would be run; nothing is executed): `tests/gui/test_window.py::test_a_tree_selection_of_several_cases_is_run_together`, `::test_only_highlighted_rows_can_be_run`, `tests/gui/test_results_model.py::test_a_selection_runs_each_test_once`.<br><br>A selection executed with a real build, through `TreePanel.run` (one function node selected): `tests/gui/test_case_editor_panel.py::test_a_case_made_in_the_editor_builds_and_runs`.<br><br>Progress and cancel with a real build: `tests/gui/test_window.py::test_a_run_shows_progress_test_by_test` (finish and cancel; the hanging test executable is checked to be gone), `tests/cli/test_run_results.py::test_build_run_reports_each_test_and_keeps_one_report_on_stdout`.<br><br>Without a build: `tests/gui/test_window.py::test_cancel_and_close_stop_a_tree_run` (cancel and close stop a queue of `version` commands), `tests/gui/test_results_model.py::test_progress_follows_the_engine_s_lines` (progress model). |
| **TOOL-UIX-220** | Per-test results identifying, for each failure, assertion, expected, actual and source location, navigable to it | met, with the limits below | `src/ectt/rep/tree.py` (`_case_node`, `_locate`, `_find_reported`), `src/ectt/gui/results.py` (`result_rows`), `src/ectt/gui/resultspanel.py` | Values and locations from a real run: `tests/cli/test_run_results.py::test_failures_lead_to_their_source` (expected and actual asserted), `::test_a_test_that_crashes_opens_where_it_is_defined`.<br><br>Listing and navigation in the window: `tests/gui/test_window.py::test_the_results_tab_lists_failures_and_opens_them`, `tests/gui/test_results_model.py::test_the_rows_are_the_tests_with_one_per_failure`. |

## Exit criterion mapping

PLAN-001 §5.4 records **no package-specific exit criterion** for WP-GUI-06. The package is judged against its
§5.5 requirements. The §6.5 P2 gate names, among other things, that the GUI "executes, inspects results/coverage";
that is a phase gate and is not assessed here as a whole.

| Criterion element | Evidence | Status |
|---|---|---|
| Owned requirements verified by test | rows above | met, with the limits below |
| Full gate green | not run for this note | not checked |

## Test run

Windows 11, Python 3.11.13, gcc 14.2.0 (MinGW-W64), `QT_QPA_PLATFORM=offscreen`, 2026-12-24, clean export of
`9a45e2a`: **34 passed, 0 skipped** — `tests/gui/test_window.py` (25), `tests/gui/test_results_model.py` (4),
`tests/cli/test_run_results.py` (4), and the one cited test of `tests/gui/test_case_editor_panel.py`. `test_window.py` also covers other GUI packages. The gcc-dependent tests
skip on a machine without gcc on PATH.

## Honest limits

- The progress and cancel test calls `TreePanel.start` with a prepared command and a hand-written harness. No
  cited test goes from selecting rows through the Run button to progress and cancel in one pass, and none
  executes a selection of several rows.
- The progress count and bar value are asserted only in the cancel variant (1 of 2); the finish variant asserts
  the final state.
- Only host-target `gcc` environments run. A unit whose cases are spread over several `.tests` files, or share one
  with another unit, is not run; a unit needing stubs must have had its harness generated once on the command line.
- The build step reports no progress count, only that a build is in progress.
- An error or timeout has no assertion, expected or actual value; it opens the test itself.
- For a generated case the "source location" is the case's entry in the `.tests` file, not C source.
- Blanks inside values show as `_`. A named file that cannot be found is reported, not opened.
- Expected and actual values are asserted at the tree-document level; the window test checks row count,
  navigation and summary, not the text of those two cells.
- Run on Windows only. Nothing here verifies the window on Linux, and no person operated the window for this note.

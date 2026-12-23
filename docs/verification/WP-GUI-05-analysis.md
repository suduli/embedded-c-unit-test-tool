# Verification Analysis Note — WP-GUI-05 (Navigation Tree, Status Aggregation, Filter and Search)

Analysis evidence for TOOL-UIX-110, -120, -130 and -140. Status: **one requirement MET, three PARTIAL**.
Executor: Claude, 2026-12-24. Work item: #304 (TASK-016). Code state: commit `9a45e2a`. Landed in `e4efbd2` (#471).
Some evidence below comes from later work: editing from WP-GUI-10 (#495), execution progress from #472 and coverage
collection from #483.

| Requirement ID | Summary Statement | Implementation Reference | Verification Evidence | Status |
|---|---|---|---|---|
| **TOOL-UIX-110** (M, T) | Hierarchical tree: project, environment, unit, function, test case | `src/ectt/rep/tree.py` (`Node`, `build_tree`), `src/ectt/cli/tree_command.py`, `src/ectt/gui/treepanel.py` | `tests/rep/test_tree.py::test_the_five_levels_and_the_counts_add_up`, `::test_the_command_prints_the_tree_or_one_node_of_it`, `tests/gui/test_tree_model.py::test_the_loaded_tree_matches_the_engine_s`, `tests/gui/test_window.py::test_the_tree_tab_shows_filters_runs_and_reports`, `::test_only_highlighted_rows_can_be_run` (clicks test-case rows) | **MET** |
| **TOOL-UIX-120** (M, T) | Each node shows pass/fail counts, coverage percentage and staleness against source | `src/ectt/rep/tree.py`, `src/ectt/gui/treepanel.py` (`_coverage`) | Counts and stale: `tests/rep/test_tree.py::test_the_five_levels_and_the_counts_add_up`, `::test_an_edited_case_makes_its_result_stale_and_uncounted`, `::test_a_source_changed_since_the_run_makes_the_result_stale`, `tests/cli/test_project_tree.py::test_running_nodes_fills_in_the_tree`. Coverage: `tests/rep/test_tree.py::test_coverage_is_summed_lines_not_an_average_and_no_data_is_not_zero`, `::test_coverage_older_than_the_source_is_left_out_and_marked`, `::test_branch_function_metrics_merge_and_aggregate_without_duplicate_denominators`, `tests/gui/test_tree_model.py::test_tree_formats_each_metric_and_missing_denominators`. Test-case nodes get no coverage figure. No window test checks the text of the pass/fail count, coverage or stale columns of a loaded tree (`tests/gui/test_theme.py` checks only the colour of a Pass cell). | **PARTIAL** |
| **TOOL-UIX-130** (M, T) | Select any node and execute, edit or report on its scope | `src/ectt/gui/treemodel.py` (`plan_runs`, `report_text`), `src/ectt/gui/treepanel.py` | Execute: `tests/gui/test_tree_model.py::test_what_running_each_level_means`, `tests/cli/test_project_tree.py::test_running_nodes_fills_in_the_tree`, `tests/gui/test_case_editor_panel.py::test_a_case_made_in_the_editor_builds_and_runs`. Report (JSON): `tests/gui/test_tree_model.py::test_the_report_is_the_engine_s_view_of_the_node`, `tests/gui/test_window.py::test_the_tree_tab_shows_filters_runs_and_reports`. Edit: only function nodes and generated cases; `tests/gui/test_case_editor_panel.py::test_a_case_is_edited_from_the_tree_and_saved` (case node), `::test_add_copy_and_remove` (function node), `::test_only_functions_and_generated_cases_can_be_edited` (checks a unit node only: Edit is disabled). That project, environment and hand-written case nodes cannot be edited either is read from `TreePanel._selected`, not tested. | **PARTIAL** (edit) |
| **TOOL-UIX-140** (S, T) | Filter and search by name, status and coverage threshold | `src/ectt/rep/tree.py` (`filter_tree`), `src/ectt/gui/treepanel.py` | `tests/rep/test_tree.py::test_name_search_ignores_case_keeps_ancestors_and_the_match_s_children`, `::test_status_filters`, `::test_coverage_threshold_boundaries`, `::test_the_command_refuses_bad_filters`, `tests/gui/test_window.py::test_the_tree_tab_shows_filters_runs_and_reports`. The window test drives only the name filter and an unreadable threshold; status and threshold filtering are tested on `filter_tree` alone. | **PARTIAL** |

## Exit criterion mapping

PLAN-001 §5.4 has no row for `WP-GUI-05`, and its §5.5 row records no exit criterion. The only recorded
acceptance line found is in EXEC-PLAN-001: "Every owned requirement is verified by its Appendix A method (T×4;
techniques: BOUNDARY VALUE ANALYSIS, EQUIVALENCE PARTITIONING) and the exit evidence is recorded; full gate green."

| Criterion element | Evidence | Status |
|---|---|---|
| Each requirement verified by test | Table above | **PARTIAL** (UIX-120, UIX-130, UIX-140) |
| Boundary value analysis | Coverage threshold, engine level: `tests/rep/test_tree.py::test_coverage_threshold_boundaries`, out-of-range values in `::test_the_command_refuses_bad_filters` | met |
| Equivalence partitioning | Node levels, outcomes and filter kinds are tested; the cited tests do not write down or label partitions | **PARTIAL** |
| Exit evidence recorded | This note | met |
| Full gate green | Not run for this note | **NOT CHECKED** |

## Test run

Windows 11, Python 3.11, 2026-12-24, GCC 14.2.0 (MinGW-W64), Qt offscreen, on an export of commit `9a45e2a`.

| File | Passed | Skipped |
|---|---|---|
| `tests/rep/test_tree.py` | 40 | 0 |
| `tests/cli/test_project_tree.py` | 12 | 0 |
| `tests/gui/test_tree_model.py` | 11 | 0 |
| `tests/gui/test_window.py` (shared with other packages) | 25 | 0 |
| `tests/gui/test_case_editor_panel.py` | 10 | 0 |
| **Total** | **98** | **0** |

## Honest limits

- Without an analysis file, a function that has no tests appears only if coverage data names it, and a changed source is seen only through
  results or coverage documents that already exist.
- The status filter `stale` is tested only for a tree with nothing stale; `error`, `timeout` and `untested` have no
  filter test.
- The coverage threshold applies to line coverage only. An unreadable or out-of-range value in the window filters
  nothing and says nothing.
- Only `gcc` host environments can be run. A unit that needs stubs must first be generated once on the command line.
- The node report is a JSON dump, not a formatted report.
- The 10,000-test scale requirement belongs to another package and is not assessed here.
- The window was not driven by hand.

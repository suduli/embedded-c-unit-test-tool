# Verification Analysis Note: WP-GUI-21 (Traceability matrix view with navigation)

Requirement: TOOL-UIX-310. Tracked as issue #144. The matrix itself is WP-TRC-01; this package gives it its first
command and a view.

## What was built

| Part | Implementation |
|---|---|
| CLI operation `trace-matrix` (the matrix over the project's cases and latest results) | `src/ectt/cli/trace_matrix.py`, `src/ectt/api/catalogue.py` |
| Traceability tab | `src/ectt/gui/traceview.py` |

The window computes no status; it shows the command's answer.

## Evidence

| Claim | Test |
|---|---|
| Verdicts follow real build-and-run results; the worst executed outcome of two environments decides | `tests/cli/test_trace_matrix.py::test_verdicts_follow_the_real_results_and_outdated_ones_never_pass` |
| A result from before a source change is `not_run`, never `pass` | same test |
| Cases with one id in two units stay apart; an unreviewed generated case does not verify | `::test_without_results_every_requirement_is_unverified_and_gaps_are_listed` |
| Unlinked requirements and tests, and unknown requirements, are listed; without a requirements file none is claimed | same test, `::test_without_a_requirements_file_unlinked_requirements_are_not_claimed` |
| A ReqIF file with relations between requirements is read; a redirected output in the Windows code page holds any title | `tests/cli/test_trace_matrix.py::test_a_reqif_file_that_links_requirements_to_each_other_is_read`, `::test_a_title_the_code_page_cannot_hold_still_gives_the_matrix` |
| A test file that cannot be read is an error, so its failing test cannot drop out and leave a requirement passing | `tests/cli/test_trace_matrix.py::test_an_unreadable_test_file_never_leaves_its_requirement_passing` |
| Results that cannot be read, an unusable environment file or scope are an error, so a recorded failure cannot drop out and leave a requirement passing; a damaged result file of a replaced run and coverage damage are not | `tests/cli/test_trace_matrix.py::test_no_matrix_while_a_recorded_failure_could_be_missing`, `::test_damage_that_cannot_hide_a_failure_leaves_the_matrix`, `tests/gui/test_trace_matrix.py::test_results_that_cannot_be_read_take_the_matrix_away` |
| So are folders that cannot be listed, links leading out of the tests or results, more files than are read, and a source spelled unlike the file its results name; a linked folder with nothing to read and a unit no longer built are not | `tests/cli/test_trace_matrix.py::test_no_matrix_while_part_of_the_results_or_tests_is_left_out`, `::test_no_matrix_while_an_environment_spells_a_unit_unlike_its_results`, `::test_no_matrix_while_test_cases_spell_a_unit_unlike_the_file`, `::test_links_that_lead_back_up_are_not_walked_again`, `::test_what_holds_no_result_or_test_leaves_the_matrix` |
| A bad requirements file is an error; an unlinkable id is named | `::test_a_bad_requirements_file_is_an_error`, `::test_a_requirement_id_that_cannot_be_linked_is_named_not_dropped` |
| Requirement and link counts in the view match the command; from a requirement to test, result and source; filter | `tests/gui/test_trace_matrix.py::test_a_requirement_leads_to_its_tests_their_results_and_the_source` |
| The view follows tree reloads and project changes; a hidden tab reads nothing | `::test_the_matrix_is_read_again_after_the_tree_and_cleared_with_the_project`, `::test_a_hidden_tab_reads_nothing_and_closing_stops_a_read` |

## Limits

- Links are made by editing `requirements` in a `.tests` file; neither the command line nor the window has an editor
  for them.
- The project layout names `requirements/imported.reqs`; nothing writes or reads it. The requirements file is given
  each time and is not remembered.
- The relations inside a ReqIF file are not read, neither between requirements nor to tests; TOOL-TRC-080 (links to
  source code) and TOOL-TRC-090 (changed requirements) are not shown.
- The matrix is not exported from the view (`ectt.trc.reqif_export` has no command).

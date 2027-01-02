# Verification Analysis Note: WP-GUI-19 (Coverage-by-analysis justification capture)

Requirements: TOOL-UIX-290, with the storage and read path of TOOL-COV-140 and TOOL-COV-150 that WP-COV-09 left to a
consumer. Tracked as issue #142.

## What was built

| Part | Implementation |
|---|---|
| Store `coverage/justifications.yaml` (SDD-003 §2.1), schema version 1 | `src/ectt/cov/justification_store.py` |
| Record extended with condition, decision expression and function | `src/ectt/cov/justification.py` |
| CLI operation `justification-add` | `src/ectt/cli/justification_commands.py`, `src/ectt/api/catalogue.py` |
| Read path: `coverage-annotate`, `coverage-run` output and HTML report, `report-generate` HTML | `src/ectt/rep/tree.py` (`unit_annotation`, `judged`), `src/ectt/cli/coverage_run.py`, `src/ectt/rep/scope_report.py`, `src/ectt/rep/html.py` |
| Window: dialog, **Justify...** on the Coverage tab and in Condition detail | `src/ectt/gui/justification.py`, `coveragepanel.py`, `mcdcdetail.py` |

The window writes nothing itself; it runs `justification-add`.

## Evidence

| Claim | Test |
|---|---|
| A line no test ran is recorded and then reads `justified` in `coverage-annotate` and in the HTML report, with author, date and rationale | `tests/cov/test_justification_store.py::test_a_justified_line_is_shown_as_justified_never_counted_and_stale_after_an_edit` (real analyze, generate-harness, build-run) |
| Justified is not counted as covered: the tree figure and the report figure rows are unchanged | same test, `::test_a_condition_is_justified_by_its_expression_and_index` |
| Editing the source invalidates the record; after a new measurement the line reads `uncovered` and the report says the record no longer applies | same test |
| A changed included file or `-D` flag lapses a record, and the construct can then be justified afresh | `::test_a_justification_lapses_when_the_code_is_compiled_from_something_else` |
| A clean rebuild, a CRLF header, a second environment and another checkout folder keep it | `::test_the_same_build_anywhere_keeps_a_justification` |
| A run without the record, a document without a run and runs built differently: not counted, the reason given, recording refused | `::test_a_justification_does_not_count_when_the_build_cannot_be_told`, `::test_the_report_of_a_document_without_its_run_does_not_count_a_justification` |
| `coverage-run` of a document built with a header since put back does not count it | `::test_coverage_of_a_header_since_put_back_is_not_justified` |
| A header replaced under an older time stamp cannot be justified against | `::test_a_file_changed_behind_the_coverage_cannot_be_justified_against` |
| A changed response file (nested) or specs file lapses a record; one that is gone leaves it unverifiable; nested, quoted, two-token and `-Wp,` forms are found | `::test_a_justification_lapses_when_a_file_of_arguments_changes`, `::test_a_file_of_arguments_that_cannot_be_read_leaves_a_record_unverifiable`, `::test_every_file_of_arguments_is_found_and_the_ones_that_cannot_be_told_are_marked` |
| Only the project folder, at a path boundary, is written as `.` in a flag (any letter case on Windows) | `::test_only_the_project_folder_itself_is_written_as_a_dot` |
| A header only asked for with `__has_include` lapses a record; the same build in another checkout with CRLF keeps it | `::test_a_header_that_is_only_asked_for_with_has_include_lapses_a_justification` |
| A record also lapses when `__has_include` only switches which header is included | `::test_an_include_that_has_include_switches_lapses_a_justification` |
| A build with `--expose-statics` is another build, and a header the unit takes only inside the harness is bound | `::test_a_build_with_statics_exposed_is_another_build`, `::test_a_header_the_unit_takes_only_inside_the_harness_is_bound` |
| A specs file that includes another builds but leaves a record unverifiable; `-Wunused-macros` does not stop the `__has_include` lines being read | `::test_a_specs_file_that_includes_another_is_recorded_as_one_that_cannot_be_told`, `::test_a_warning_that_mode_of_the_preprocessor_refuses_does_not_hide_the_kept_lines` |
| With no coverage at all, no record is called invalidated or unverifiable | `::test_without_coverage_no_record_is_called_unverifiable` |
| A covered construct wins over a record | `::test_covered_wins_over_a_justification` |
| One condition of a decision, by line, expression and index; its report mark; its invalidation | `::test_a_condition_is_justified_by_its_expression_and_index` |
| Covered, uninstrumented, unmeasured, blank and unknown inputs are refused and nothing is written | `::test_what_is_not_an_uncovered_construct_or_is_blank_is_refused_and_nothing_is_written`, `::test_a_unit_without_current_coverage_cannot_be_justified`, `::test_an_analysis_of_other_source_is_refused_for_a_condition` |
| A malformed store is an error and is left as it is; a failed write leaves the old file | `::test_a_malformed_store_is_an_error_and_is_left_as_it_is`, `::test_a_write_that_fails_leaves_the_old_store_and_no_temporary_file`, `::test_a_damaged_store_stops_the_annotation_and_the_report` |
| The window path, line and condition | `tests/gui/test_justification.py` |
| Control characters in the author or rationale leave the store readable; redirected output in a code page does not fail the command after it wrote | `::test_text_the_store_cannot_hold_as_written_is_recorded_and_read_back`, `::test_a_recorded_justification_is_reported_even_when_the_output_cannot_hold_its_text`, `tests/prj/test_yaml_adapter.py::test_every_character_of_a_text_survives_dump_and_load` |

## Limits

- No command or window action lists, edits or removes a record; the store is edited by hand. A record made
  invalid by a source change stays listed until deleted.
- A record names no environment: it applies wherever the construct did not run.
- No test drives a coverage threshold with a justification present; thresholds are computed from counts that never
  see the store.
- The binding is to whole files, as WP-COV-09 decided: an edit anywhere in the unit or a project file it includes
  invalidates the record, and so does any change to the flags, their order included.
- Not part of the binding: files outside the project root other than `@file` and `-specs=` files, linked objects and
  libraries, the compiler and its version, environment variables that change the include search. A change there can
  make a justified construct reachable without lapsing the record.
- With `--expose-statics` the harness's own text is not bound, only the project files the unit and harness take in.
- A file added since the run (a shadowing header, or one `__has_include` asks for) is seen at the next `build-run`.
- `__has_include` is looked for in the unit's files as text, not in the flags. For such a unit the kept lines are
  bound, so conditionals that follow the platform lapse the record on another platform.
- A specs file found only in the compiler's own folders, or one that uses `%include`, leaves a record unverifiable.
- A flag that names a folder outside the project lapses on a machine where it reads differently, as does an argument
  file that spells out the project folder.
- Condition detail and the window's HTML report judge only the newest coverage document, so they can count a record
  that the Coverage tab reports unverifiable for merged runs built differently.
- Coverage from before `build-run` wrote `compiled`, or from documents copied in by hand, cannot carry a
  justification.
- The certification report is given digests by its caller and no command does that; a stored record counts there only
  if the caller supplies `ectt.rep.tree.build_digest`, not a digest of the source text.
- A partly run line, a single branch or a whole function cannot be justified, only a line no test ran or a condition.
- TOOL-COV-140 is met in part: `coverage-annotate`, `coverage-run` and its HTML report, and the HTML report of
  `report-generate` show justifications, the other reports do not.
- A condition whose unshown outcome is unknown (a ternary GCC may have swapped) cannot be justified.
- The certification report (`ectt.rep.certification`) accepts the records but no command feeds it the store.
- The project tree and `summary-report` do not show justifications and do not read the store.
- Two `justification-add` runs at the same moment can lose one record; the store is atomic per write, not locked.
- `justification-add` checks the coverage merged over all runs; Condition detail shows the last run that published
  coverage, so it can offer a condition the command then refuses.

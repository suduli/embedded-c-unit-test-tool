# Verification Analysis Note — WP-GUI-10 (Tabular Test Case Editor)

Analysis evidence for TOOL-UIX-150, verified under WP-GUI-10. Status: **implemented** (evidence-backed), with the
limits listed below. Executor: Claude, 2026-12-23. Work item: #133.

## Acceptance criteria

PLAN-001 records none for this package. These are the criteria drafted in the plan
(`docs/superpowers/plans/2026-12-23-wp-gui-10-test-case-editor.md`); the work was started on them at the owner's
request.

| # | criterion | evidence |
|---|---|---|
| 1 | One row per case, one column per parameter, accessed global, return and expected global | `test_the_form_lists_what_a_case_of_the_function_can_hold`, `test_columns_come_from_the_cases_without_an_analysis` |
| 2 | Add, edit, copy and delete reach the `.tests` file and `generate-harness` accepts the result | `test_a_case_made_in_the_editor_builds_and_runs` (real GCC: one pass, then one fail), `test_add_copy_and_remove` |
| 3 | An id never changes, and no two cases of a unit share one | `test_an_id_used_in_another_file_of_the_unit_is_refused`, `test_an_id_removed_but_not_yet_saved_is_not_handed_out_again`, `test_new_ids_fit_the_generator` |
| 4 | Only what was edited changes | `test_an_edit_changes_only_the_named_value`, `test_saving_one_case_leaves_the_others_as_they_were`, `test_a_case_without_a_digest_does_not_block_a_save` |
| 5 | A file changed by someone else is not overwritten | `test_a_file_changed_since_it_was_shown_is_not_overwritten`, `test_after_a_refused_save_reload_reads_the_file_again` |
| 6 | Comments are not dropped without agreement | `test_comments_need_consent`, `test_comments_are_dropped_only_after_a_yes` |
| 7 | Unsaved edits are not lost without a question | `test_a_value_still_being_typed_is_not_lost_on_close`, `test_reloading_the_tree_and_opening_again_keep_unsaved_edits` |
| 8 | Everything the tab does is possible with the three commands | every read and write goes through `test-case-form`, `test-case-show` and `test-case-save`; only the suggested id of a new case comes from a shared helper (`tcm.edit.next_case_id`) |

## Review

Three independent reviewers (file fidelity, agreement with the generator, window state) and one checker ran on the
finished branch. Eleven defects were confirmed and fixed in one commit, "Fix the test case editor review findings".
That fix commit has not been reviewed again.

## Limits

- With an analysis file, no case is added to a static function or to one with a struct or union parameter; existing
  cases can still be edited. A float result is editable only where the case already holds a tolerance.
- Without an analysis file the tab has no types: it applies the float rule only when a case of the function holds a
  tolerance, and cannot tell a static function or a struct parameter.
- The tab cannot set a tolerance.
- Pointer and array parameters are offered as text; the tab does not check that the text compiles (WP-GUI-11).
- The tab was rendered in light and dark without showing a window; it has not been driven by hand.

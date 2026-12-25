# Verification Analysis Note — WP-GUI-14 (C test source editor)

Analysis evidence for TOOL-UIX-200. Status: **implemented**, with the limits listed below. Work item: #137.

## Acceptance criteria

PLAN-001 records none for this package; these are taken from the requirement and the work plan. Tests are in
`tests/gui/test_c_editor.py`.

| # | criterion | evidence |
|---|---|---|
| 1 | Line numbers and C colouring, kept after an edit | `test_lines_are_numbered_and_coloured_and_stay_so_after_an_edit` |
| 2 | A saved file keeps its encoding and line ending | `test_a_saved_file_keeps_its_line_endings_and_encoding` |
| 3 | No file is overwritten without agreement | `test_a_file_changed_on_disk_is_not_overwritten_without_a_yes`, `test_a_new_file_is_saved_under_a_chosen_name_and_replaces_another_only_on_a_yes` |
| 4 | Unsaved edits are not lost without a question | `test_unsaved_edits_are_asked_about_and_discard_reads_the_file_again`, `test_the_window_asks_before_closing_over_unsaved_source` |
| 5 | A unit under test is not written (TOOL-NFR-070) | `test_a_unit_under_test_is_shown_read_only`, `test_a_unit_that_is_gone_does_not_unprotect_the_others`, `test_a_file_that_turns_out_to_be_a_unit_is_not_saved` |
| 6 | Usable with the keyboard | `test_escape_leaves_the_editor`, Ctrl+S |
| 7 | A hand-written test is edited and the edit is what runs | `test_a_hand_written_test_is_edited_at_its_line_and_the_edit_is_what_runs` (real GCC) |

## Limits

- Hand-written tests run only from the user regions of a generated `harness.c`. A separate `.c` file that includes the
  harness header (`ectt.tcm.ctest`) can be edited but no command builds or runs it.
- **Edit tests** opens a hand-written test only after it has run once: the tree learns the harness from the run.
- Read-only protection covers the units of the loaded tree, not headers or other sources.
- Latin-1 is assumed for a file that is not UTF-8; its bytes are kept, but other code pages display wrongly.
  UTF-16 files are not opened. Files over 2 MB are not opened; over 200,000 characters they are shown without colours.
- No find, no completion, no compiler diagnostics in the editor.
- Rendered offscreen only; not driven by hand.

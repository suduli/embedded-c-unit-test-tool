# Verification Analysis Note — WP-GUI-11 (Nested Type-Aware Value Editor)

Analysis evidence for TOOL-UIX-160 and TOOL-UIX-170. Status: **implemented** (evidence-backed), with the limits listed
below. Executor: Claude, 2026-12-25. Work item: #134. This note does not close the work package.

## Acceptance criteria

PLAN-001 records none for this package. These follow the criteria proposed on #134.

| # | criterion | evidence (`tests/gui/test_nested_editor.py`) |
|---|---|---|
| 1 | A nested struct, union and array value is entered at any depth and round-trips through the `.tests` file | `test_what_is_saved_builds_runs_and_passes`, `test_a_stored_path_is_shown_in_its_tree_again` |
| 2 | What is saved builds, runs and passes | `test_what_is_saved_builds_runs_and_passes` (real GCC) |
| 3 | Enumerations are chosen by name | `test_enumerations_are_a_list_of_names` |
| 4 | Invalid and out-of-range values are refused with a reason | `test_an_invalid_literal_is_refused_with_a_reason` |
| 5 | A union holds one member | `test_choosing_another_union_member_drops_the_first`, `test_the_generator_refuses_a_path_it_cannot_carry_out` |
| 6 | A path the harness cannot carry out is refused, not dropped | `test_the_generator_refuses_a_path_it_cannot_carry_out` |

The engine part was needed: before it, the generator refused every member or element path, so a tree that only wrote
the file would have stopped the unit's build.

## Limits

- Not offered: unnamed members (bit padding, C11 anonymous struct or union members), composite return values, the
  pointee of a pointer member (it is typed as a C expression), pointer and `long double` members of globals. Output
  parameters and the pointee of a pointer parameter were a limit until #572; see the note below.
- Integer ranges are the widest a type can have (`long` is taken as 64 bits); the generated read-back check catches a
  value the target's type cannot hold. A float member of a parameter has no read-back check.
- A float member of a global can be expected only where the case already has a tolerance for that path.
- A `const` member of a global is not recorded by the analysis; giving it an initial value stops the build.
- A name or C expression is not type-checked by the editor.
- An array shows its first 1024 elements.
- The run was checked on Windows with GCC 14 only; not on Linux, a cross target or with Clang. No manual session on a
  visible desktop and no screen reader pass; no latency measurement on a large type. No undo.

## Note of 2027-01-02: pointer inputs and output parameters (#572)

What the commands and the window do, each shown by the test named:

- `test-case-form` says what a pointer parameter points to and whether the function can write through it; `void *`, a
  pointer to a pointer and a pointer to an opaque struct have no elements:
  `test_the_form_says_what_a_pointer_points_to_and_whether_it_is_an_output` (`tests/cli/test_test_case_commands.py`).
- `test-case-save` sets, removes and copies an expected output and leaves other cases as they were:
  `test_an_expected_output_is_saved_shown_copied_and_removed` (same file). A removed output takes its tolerance along:
  `test_an_expected_output_is_set_removed_with_its_tolerance_and_copied` (`tests/tcm/test_edit.py`).
- An analysis loaded on the Scope tab reaches the project tree, before or after the project is opened, so a function
  without tests is listed and **Edit tests** shows its inputs as columns:
  `test_an_analysis_loaded_on_scope_lists_functions_whose_inputs_can_be_edited` (`tests/gui/test_scope_analysis.py`).
- Elements and expected outputs entered in the editor are saved, and the harness made from them builds, runs and passes:
  `test_what_is_saved_builds_runs_and_passes` (`tests/gui/test_pointer_inputs.py`, real GCC). A wrong output fails with
  its path: `test_wrong_outputs_fail_with_the_expected_and_the_actual_value` (`tests/cli/test_build_run_test_cases.py`).

Run on Windows with GCC 14 only, without a visible desktop.

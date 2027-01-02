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

- Not offered: unnamed members (bit padding, C11 anonymous struct or union members), composite return values, output
  parameters, the pointee of a pointer (a pointer parameter or pointer member of a parameter is typed as a C
  expression), pointer and `long double` members of globals.
- Integer ranges are the widest a type can have (`long` is taken as 64 bits); the generated read-back check catches a
  value the target's type cannot hold. A float member of a parameter has no read-back check.
- A float member of a global can be expected only where the case already has a tolerance for that path.
- A `const` member of a global is not recorded by the analysis; giving it an initial value stops the build.
- A name or C expression is not type-checked by the editor.
- An array shows its first 1024 elements.
- The run was checked on Windows with GCC 14 only; not on Linux, a cross target or with Clang. No manual session on a
  visible desktop and no screen reader pass; no latency measurement on a large type. No undo.

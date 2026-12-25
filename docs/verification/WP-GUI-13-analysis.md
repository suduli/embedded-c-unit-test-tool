# Verification Analysis Note — WP-GUI-13 (Ranged and Boundary Input Authoring)

Analysis evidence for TOOL-UIX-190. Status: **implemented** (evidence-backed), with the limits listed below.
Executor: Claude, 2026-12-25. Work item: #136. This note does not close the work package.

## Acceptance criteria

PLAN-001 records none for this package. These follow the criteria proposed on #136.

| # | criterion | evidence (`tests/gui/test_range_inputs.py`) |
|---|---|---|
| 1 | Range and boundary values are those of the engine (`tcm.ranged`, `tcm.derivation`) | `test_a_range_is_counted_as_the_engine_expands_it`, `test_boundary_values_and_the_invalid_ones_outside_what_the_type_holds`, `test_boundary_combinations` |
| 2 | The number of cases is shown before they are created, and as many are saved | `test_the_count_is_shown_before_anything_is_made`, `test_as_many_cases_are_saved_as_were_shown` |
| 3 | Cancelling creates and writes nothing | `test_cancel_makes_and_writes_nothing` |
| 4 | A wrong range is refused with its reason | `test_a_wrong_range_is_said_and_makes_nothing` |
| 5 | An enormous expansion is counted without being made, and refused above 1000 | `test_an_enormous_expansion_is_counted_without_being_made` |

The cases are saved by `test-case-save` as copies of the base case. There is no command that expands or counts a
range, though: that step exists only in the window, over the engine's functions.

## Choices

- Case ids are the usual `<function>.<n>`, not the engine's `<base>.r.<name>=<value>`: the generator accepts only
  letters, digits, `_`, `.` and `-` in an id.
- Ranged cases keep the base case's expected results (as `expand_case` does); boundary cases have none (as
  `vectors_to_cases` does).

## Limits

- No CLI or API operation expands or counts ranges (a terminal can only save cases already worked out).
- Creating and saving run on the window thread. At the 1000-case cap, measured offscreen on the development machine:
  0.67 s to create and 0.93 s to save.
- Integer and `_Bool` parameters and globals only; not members of structured values, floats or enumerations.
- Equivalence classes and classification trees are not offered.
- The expanded cases are stored one by one; the range itself is not kept.
- No build of the expanded cases was run in a test of its own; they are ordinary cases.
- Checked on Windows, offscreen; no visible desktop session or screen reader pass.

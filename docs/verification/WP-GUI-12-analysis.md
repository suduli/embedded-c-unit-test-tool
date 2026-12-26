# Verification Analysis Note — WP-GUI-12 (stub configuration view)

Analysis evidence for TOOL-UIX-180. Status: **partial**: stubbing cannot be turned on or off, see the limits.
Work item: #135.

## Acceptance criteria

PLAN-001 records none for this package; these are taken from the requirement and the work plan. Tests are in
`tests/gui/test_stub_view.py`.

| # | criterion | evidence |
|---|---|---|
| 1 | Every external dependency of the environment is listed; those of the case's unit can be set | `test_every_dependency_of_the_environment_is_listed_and_only_this_units_can_be_set` |
| 2 | Return value, return sequence, output parameter values and expected calls are saved by `test-case-save` and run | `test_stubs_set_in_the_view_are_saved_run_and_fail_when_the_expectation_is_wrong` (real GCC, a pass and a fail) |
| 3 | A case that was not edited keeps its digest | same test |
| 4 | Copied and ranged cases keep their stubs; removing the last setting still builds | `test_copies_and_ranges_keep_their_stubs_and_removing_the_last_one_still_runs` (real GCC) |
| 5 | A badly formed setting (mode, value, name, count) is not written | `test_a_badly_formed_stub_setting_is_not_written` |
| 6 | The engine says what each dependency allows | `test_the_form_names_each_dependency_and_why_one_cannot_be_programmed` |

## Limits

- **Enable or disable stubbing is not provided.** Neither the environment nor the `.tests` format records it, and a run
  from the tree links no further source, so a function left unstubbed would not link. Stubbing is all external callees
  (`generate-harness --stubs auto`).
- **Argument checks and call-order expectations are not provided.** The stub runtime records both, but a data-driven
  case can express only the call count; adding them needs new `.tests` fields and generator checks.
- A dependency of another unit is listed but set from that unit's cases. Listing asks `scope-preview` once per unit.
- Output values are for non-const pointers to scalars only; a struct output needs a callback, which the view does
  not write. A struct return cannot be given as a braced value.
- The values are checked for shape when saved, and against the C types only when the harness is compiled. Save does
  not read the analysis either: a setting for a function that is not a dependency, a return value for a `void` function
  or an unknown output parameter is saved by the command (the view offers none of these), and `generate-harness` then
  refuses the whole unit. A value that does not compile, such as `0` for a struct return, stops the whole unit's build.
- Rendered offscreen only; not driven by hand.

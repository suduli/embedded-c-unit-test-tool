# Verification Analysis Note — WP-GUI-12 (stub configuration view)

Analysis evidence for TOOL-UIX-180. Status: **partial**: stubbing cannot be turned on or off, see the limits.
Work item: #135.

## Argument checks and call order

`.tests` had a field only for the call count. Added: a stub's `expect_args` (parameter to one value per call, `""` not
checked) and the case's `expected.call_order` (a list of stub names; never derived from the order of the `stubs`
mapping). The stubs themselves are unchanged: the checks are generated into `harness.c` over the journal and order log
they already keep.

Decisions:

- Both keys are left out when unset, so older files, case digests, recorded results, CSV exports and candidate ids do
  not change (`test_a_file_without_the_new_keys_keeps_its_digest_and_its_bytes`,
  `test_exports_and_candidate_ids_without_the_new_keys_are_unchanged`).
- `schema_version` stays 1. `.tests` has no minor version, and an older `.tests` reader refuses an unknown key by name, so it
  cannot run a case without its checks. SDD-002 section 3 reserves a minor increment for additions whose omission cannot
  change execution; these do, and rest on that refusal instead, as earlier additions did.
- The argument is read only when `call_order(n-1)` is not 0, which is false both for a call this case did not make and
  for one past the journal; reading there would give an earlier case's or the first call's value.
- `call_order` is the exact log of all stub calls (`ectt_stub_verify_order`). The case resets the stubs first when the
  log is not empty, which happens when hand-written tests run before it in one process.

## Acceptance criteria

PLAN-001 records none for this package; these are taken from the requirement and the work plan. Tests are in
`tests/gui/test_stub_view.py`.

| # | criterion | evidence |
|---|---|---|
| 1 | Every external dependency of the environment is listed; those of the case's unit can be set | `test_every_dependency_of_the_environment_is_listed_and_only_this_units_can_be_set` |
| 2 | Return value, return sequence, output parameter values and expected calls are saved by `test-case-save` and run | `test_stubs_set_in_the_view_are_saved_run_and_fail_when_the_expectation_is_wrong` (real GCC, a pass and a fail) |
| 3 | A case that was not edited keeps its digest | same test |
| 4 | Copied and ranged cases keep their stubs; removing the last setting still builds | `test_copies_and_ranges_keep_their_stubs_and_removing_the_last_one_still_runs` (real GCC) |
| 5 | A badly formed setting (mode, value, name, count, argument list, order) is not written | `test_a_badly_formed_stub_setting_is_not_written`, `test_a_badly_formed_call_order_is_not_written` |
| 6 | The engine says what each dependency allows | `test_the_form_names_each_dependency_and_why_one_cannot_be_programmed`, `test_a_return_value_is_not_offered_for_a_struct` |
| 7 | Argument checks and call order set in the view are saved, kept by edits and copies, and run | `test_argument_checks_and_call_order_set_in_the_view_are_saved_run_and_fail`, `test_an_order_alone_still_runs_and_a_name_that_is_no_dependency_is_not_taken` (real GCC) |
| 8 | A right and a wrong argument, a missing call, a value left by the previous case, journal and order-log overflow, a right and a wrong order | `tests/cli/test_stub_expectations.py` (real GCC) |
| 9 | What cannot be generated is refused and nothing is written | `test_what_cannot_be_generated_is_refused_and_nothing_is_written` (`tests/cli/test_stub_expectations.py`) |
| 10 | The fields survive the file, CSV, edit, copy and range, and count in digests and candidate ids | `tests/tcm/test_stub_expectation_fields.py` |
| 11 | An empty call order in a `.tests` or CSV file is refused; `[]` in a save still removes the order | `test_a_malformed_value_is_refused`, `test_an_empty_order_typed_into_the_csv_is_refused` (`tests/tcm/test_stub_expectation_fields.py`), `test_an_order_alone_still_runs_and_a_name_that_is_no_dependency_is_not_taken` |
| 12 | A struct or union return given as an object, element or member builds and runs; a value that names nothing is refused | `test_a_struct_return_given_as_any_object_expression_still_builds` (real GCC, `tests/cli/test_stub_expectations.py`), `test_a_struct_return_that_names_something_is_left_to_the_compiler` and `test_a_struct_return_that_names_nothing_is_refused` (`tests/gen/test_stubctl.py`) |

## Limits

- **Enable or disable stubbing is not provided.** Neither the environment nor the `.tests` format records it, and a run
  from the tree links no further source, so a function left unstubbed would not link. Stubbing is all external callees
  (`generate-harness --stubs auto`).
- **Argument checks compare integers, `_Bool` and enums only.** Pointers (strings included), structs and unions have no
  comparison; floats have no tolerance field. The type must be one the analysis records, or `uint8_t` to `int64_t` or
  `size_t`; another typedef that only a stubbed prototype uses is refused as unrecorded.
- The journal keeps 16 calls of a stub and the order log 64 calls; a check beyond them fails as `not-recorded`. The
  capacities are the generator's and no case can raise them.
- The call order covers every call to a programmable stub; a partial order ("A before B") cannot be written. A stub
  that cannot be programmed (variadic, function-pointer or array parameter) records nothing, so its calls are neither
  counted nor ordered.
- A callback stub is checked like any other: calls and arguments are recorded before the callback runs.
- CSV import of a mapped (foreign) table has no target for either field.
- A dependency of another unit is listed but set from that unit's cases. Listing asks `scope-preview` once per unit.
- Output values are for non-const pointers to scalars only; a struct output needs a callback, which the view does
  not write.
- A function returning a struct or union is offered no return value, and `generate-harness` refuses a number for one.
  A value that names anything (an object, element, member, macro or call), written by hand, is left to the compiler.
  In a sequence, a `static const` array, an object does not build (it is not a constant), and a named value that is only
  a number (a scalar macro, `(int)0`) fills one member of a struct rather than a whole value, so the sequence can be read
  past its end. The type is recognised when it is spelled `struct`/`union` or recorded in the analysis; a typedef name of
  a struct that only the stubbed prototype uses is not recorded, so a number for it still stops the unit's build.
- A floating literal as an expected argument value is refused; a floating macro or cast is truncated to an integer, as
  `expected.return` already is.
- An older version importing a CSV export drops `expect_args` and reports only a digest mismatch; a CSV with the
  `expected_call_order` column it refuses as an unknown column.
- The values are checked for shape when saved, and against the C types only when the harness is compiled. Save does
  not read the analysis either: a setting for a function that is not a dependency, a return value for a `void` function
  or an unknown output parameter is saved by the command (the view offers none of these), and `generate-harness` then
  refuses the whole unit. A value that does not compile stops the whole unit's build.
- Rendered offscreen only; not driven by hand.

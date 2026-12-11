# WP-EXH-01 — Host execution and per-test result reporting

Status: in progress (overnight lane A, 2026-11-19)
Requirements: TOOL-EXE-010, TOOL-EXE-020
Design elements: DSN-EXH-010 (execute half of EXE-010 + normalisation; the build half is DSN-BLD-010/CMP-BLD)
Dependencies: WP-BLD-01 (implemented: `ectt.bld`), WP-TCM-01 (implemented: `ectt.tcm`)
Decisions applied as written (not re-decided):
- **D-02, option (a)** (owner answer 2026-11-19): stable ids plus content digests; result records bind to the digest of the test definition they executed (SDD-003 §7 amendment, commit 15719e4).
- **T-14 run-integrity acceptance** (EXEC-PLAN-001 §7.4 card T-14; NR-17/18/19 semantics from docs/reviews/2026-11-07-subsystem-requirements-and-tasks.md): NR-17 RunAttempt allocated before build, build failure is a first-class attempt record; NR-18 pass requires finalized per-attempt result records, exit(0) alone is abnormal; NR-19 exact artifact↔test binding checked before every run — implemented under D-02(a) as content-digest binding.

## Acceptance criteria

Derived from the SRS texts (SRS-001 lines 354–356), DSN-EXH-010, SDD-002 §6 (S3 Result Set model and §6.1 contract points), and the T-14 run-integrity acceptance. PLAN-001 §5.4 records no package-specific criterion for CMP-EXH (flagged for reconciliation) — these are the derived, reviewable criteria:

1. **AC-1 (EXE-010 — execute half).** The runner invokes a built harness executable on the development host — directly, no shell, no network — captures its output stream, and normalises it at the runner boundary into one result record per test case. Downstream sees only normalised records, never framework output.
2. **AC-2 (EXE-020 — per-test reporting).** A `fail` record identifies the assertion, expected value, actual value, and source location (file and line). A `pass` record carries no failure records. Outcomes are restricted to the S3 set (pass | fail | error | timeout | not_run). A RESULT line for a test that was not allocated, a duplicate result, or an unparseable line is rejected with a named error — no results may be invented.
3. **AC-3 (NR-17 — attempt before build).** A run attempt is allocated (with execution metadata and test allocations) before the build is invoked. A build failure is recorded as a first-class attempt record carrying structured diagnostics, and yields a run outcome of `build_failed` — never `pass` — without fabricating result records.
4. **AC-4 (NR-18 — finalized records decide).** A run aggregates to `pass` only when every allocated test has a finalized result record with outcome `pass`. Any allocated test without a finalized record makes the outcome `incomplete`. Records violating their invariants (a pass with failures, a fail without failures, an executed record without a test digest) are unconstructible. The process exit status is never consulted to decide pass.
5. **AC-5 (NR-19 + D-02 — binding checked before every run).** Before execution, every allocated test's artifact-recorded content digest is checked against the test's current content digest. A mismatched (stale) test's results are not accepted as current evidence — the test lands in `not_executed` — and the run outcome is `incomplete`, never `pass`.
6. **AC-6 (partial and not_executed are fields).** Allocated tests absent from the harness stream land in `not_executed` with `partial=true` — a subset run cannot be presented as a full one because the flag travels with the data (SDD-002 §6.1).
7. **AC-7 (determinism, no wall-clock, no network).** The harness result-stream protocol carries no timing values; the normaliser leaves `duration_ms` unset. Result-set dumps are byte-deterministic canonical JSON with `schema_version` first (SDD-002 §6 sketch, ADR-002 JSON-for-exchange rule). The package performs no network I/O.

## Harness result-stream protocol (normalisation target)

Defined by this package as the normalisation target for generated harnesses
(DSN-EXH-010: framework output is normalised at the runner boundary). Line
protocol on the harness's stdout; blank lines and non-protocol lines are
ignored:

```
RESULT <test_id> <outcome>
FAILURE <test_id> <assertion> <expected> <actual> <file> <line>
```

- `<outcome>` is `pass`, `fail`, or `error` (the harness never emits `timeout`/`not_run`; those are supervisor/selection outcomes).
- Every field is a single non-empty token without whitespace; `<line>` is a positive integer.
- A `FAIL` result must be followed by at least one matching `FAILURE` line; a `FAILURE` for a test that never reports `RESULT` is a malformed stream.
- The generated harness (WP-GEN) must emit this protocol — recorded as a second-pass item.

## Requirement → implementation → tests

| Requirement | Implementation | Tests (tests/exh/test_runner.py) |
|---|---|---|
| TOOL-EXE-010 (execute half) | `ectt.exh.runner.run_harness` — direct subprocess invocation of the built executable, output captured and normalised | `test_happy_path_reports_one_record_per_result_line`, `test_missing_executable_raises_named_error` |
| TOOL-EXE-020 | `ectt.exh.results` — `ResultRecord`/`AssertionFailure`/`SourceLocation` with construction-time invariants; strict stream parser | `test_fail_record_carries_assertion_expected_actual_location`, `test_pass_record_carries_no_failures`, `test_unknown_test_result_is_rejected`, `test_duplicate_result_is_rejected`, `test_malformed_stream_is_rejected` |
| T-14 NR-17 | `ectt.exh.runner.allocate_attempt` / `record_build_failure` / `build_failed_run` | `test_attempt_is_allocated_before_build_with_allocations`, `test_build_failure_is_first_class_attempt_record` |
| T-14 NR-18 | `finalize_result` invariants + `aggregate_outcome` over finalized records | `test_pass_aggregation_requires_finalized_records_for_every_allocation`, `test_record_invariants_are_enforced`, `test_exit_status_is_never_consulted_for_outcome` |
| T-14 NR-19 / D-02 | `check_test_bindings` digest check before execution; stale tests not executed | `test_stale_binding_prevents_execution_and_reports_not_executed` |
| SDD-002 §6.1 | `partial` / `not_executed` travel with the data | `test_missing_results_mark_run_partial`, `test_stale_binding_prevents_execution_and_reports_not_executed` |
| determinism | canonical JSON dump, protocol carries no timing | `test_result_set_dump_is_deterministic_canonical_json` |

Uncovered: none — AC-1..AC-7 each have at least one named test. Timeout
enforcement, crash isolation, and the exit-code contract are WP-EXH-02 scope
(TOOL-EXE-030/040/060) and intentionally absent here.

## Second-pass items

- PLAN-001 §5.4 has no package-specific acceptance criterion for WP-EXH-01; the derived criteria above should be reviewed and reconciled into the plan (owner edit).
- T-14's document side: run-integrity acceptance wording into PLAN-001 §5.4 (WP-EXH-01/02, WP-CBT-01 exit criteria) and NR-17..19 wording into SRS-001 — owner edits, out of lane scope.
- The generated harness (WP-GEN) must emit the RESULT/FAILURE protocol defined above; coordinate when WP-GEN harness emission lands.

## Build and run from the command line (`build-run`, issue #432)

Added 2026-12-11. `ectt.bld.hostbuild` (DSN-BLD-010, first host path) and the
`build-run` command take a generated harness and its unit through GCC and
`run_isolated`.

Evidence, all with a real GCC and skipped where none is on `PATH`:

| Claim | Test |
|---|---|
| analyze, generate-harness, build and run on a real project; the result set from compiled C reaches the parser (the follow-up recorded above and in `ectt.gen.protocol`) | `tests/cli/test_build_run.py::test_passing_tests_exit_zero_and_write_the_result_set` |
| a failing check carries assertion, expected, actual and location; a crash is `error`; the other tests still report | `::test_failure_and_crash_are_reported_per_test` |
| a hang is `timeout` | `::test_a_hanging_test_times_out` |
| a build failure is a run outcome and no earlier report survives it | `::test_a_build_failure_replaces_the_previous_results`, `::test_a_compile_error_leaves_no_results_file` |
| test selection and test discovery | `tests/bld/test_hostbuild.py` |
| a test that prints `FAILURE` and then dies, or prints undecodable bytes, costs only its own result | `tests/exh/test_supervisor.py` |

Changed behaviour: in `run_isolated` a process that reports no `RESULT` line is
an `error` result even when it printed `FAILURE` lines (it raised before).
`run_harness` is unchanged.

Limits:

- `TOOL-ING-200` is **not** met on this path: no authored link plan is read, and
  the link is the files named on the command line. A plan's inputs carry a
  recorded sha256, which does not fit objects rebuilt on every edit.
- Every run rebuilds everything (no DSN-BLD-020) and one set of `--cflags`
  applies to every source; flags are not read from the compilation database.
- A test is bound to the digest of `harness.c` only, not of the unit or its
  headers. A list of tests that cannot be preprocessed gives `build_failed` with
  no run attempt, because there are no test ids to allocate (NR-17).
- Exit status is ignored (NR-18), so a process that crashes after reporting
  `pass` is still a pass.
- `ectt_register_setup` and `ectt_register_teardown` have no call site before
  the first test; a test calls its own set-up.
- Not covered: coverage, cross compilers. (`.tests` data files: see below.)

## `.tests` cases (issue #434)

Added 2026-12-11. `ectt.gen.datacase` converts data-driven cases to generated C;
`build-run` runs each one and binds its result to the case's content digest.
All evidence is in `tests/cli/test_build_run_test_cases.py`, with a real GCC:

| Claim | Test |
|---|---|
| parameters, return, float tolerance, `void` and no-argument calls, programmed stubs; each result carries the case's content digest | `::test_cases_pass_and_bind_to_their_content_digests` |
| integer results of every width and sign, typedef names included, compare and print as numbers (issue #436) | `::test_integer_results_of_every_width_and_sign_pass`, `::test_wrong_integer_results_fail_and_print_the_actual_value` |
| scalar globals are set before the call and checked after it; a value a global cannot hold fails the case (issue #436) | `::test_global_values_are_set_before_the_call_and_checked_after`, `::test_wrong_globals_fail_and_print_the_actual_value`, `::test_an_initial_value_the_global_cannot_hold_fails_the_case` |
| a wrong return and a wrong call count fail their own case | `::test_wrong_return_and_call_count_fail_their_own_case` |
| what cannot be rendered is refused by name and nothing is written | `::test_what_cannot_be_rendered_is_refused_by_name` |
| a file changed after generation runs nothing | `::test_cases_changed_after_generation_are_not_run` |
| edited generated cases run nothing | `::test_edited_generated_cases_are_not_run` |
| regeneration keeps hand-written tests and refuses an edited case section | `::test_hand_written_tests_run_beside_the_cases`, `::test_an_edited_case_section_is_not_overwritten` |

Limits:

- Output parameters, composite returns and relative tolerances are refused. So
  are static, array, pointer, struct and union globals.
- A case whose recorded digest is missing or outdated is listed by
  `generate-harness` but still runs.
- The digest covers the case only, not callbacks it names in the harness.

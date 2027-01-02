# Verification Analysis Note — WP-COV-06 (Uninstrumentable Expression Detection)

Analysis evidence for the requirements PLAN-001 §5.5 allocates to WP-COV-06, read at commit `9a45e2a`.
SRS-001 gives both the verification method *T* (test). **Result: PARTIAL — the §5.4 exit criterion is not met.**
`WP-COV-05-analysis.md` covers part of the same code.

| Requirement ID | Summary Statement | Status | Implementation Reference | Argument and test evidence |
|---|---|---|---|---|
| **TOOL-COV-080** | Detect and report boolean expressions the compiler could not instrument for MC/DC, including those exceeding condition-count limits | met for decisions in the analysis inventory, with the limits below | `src/ectt/cov/mcdc.py` (`measure_mcdc`, `_match`, `_skipped`), `src/ectt/cli/coverage_run.py`, `src/ectt/rep/html.py` | Every decision without a usable record is listed with a reason (`over_condition_limit`, `constant_decision`, `no_condition_record`, `ambiguous_record`) and never counted as covered. `tests/cov/test_mcdc.py::test_a_decision_over_the_probed_limit`, `tests/cov/test_gcc14_real_output.py::test_real_condition_limit` (raw GCC capture: 64 has records, 65 none), `tests/cov/test_mcdc_mutation.py::test_the_oracle_outcomes_are_the_contracts`, `tests/rep/test_html_mcdc.py::test_the_mcdc_section_states_form_mechanism_and_per_condition_detail` (a decision's reason on the page), `tests/cov/test_gcc14_o2_polarity.py::test_at_o2_the_value_decisions_lose_their_records` (raw capture only: at `-O2` the records are absent; it does not run the product's reporting). |
| **TOOL-COV-190** | Probe and record, per pinned backend configuration, the effective maximum condition count and the availability of limit-tuning options, as run evidence; a decision over the recorded maximum is `unmeasured` with that limit in its reason; no documentation-derived limit replaces the probed value | **PARTIAL** | `src/ectt/tch/mcdc.py` (`probe_condition_limit`, `ConditionLimitProbe`, `plan_mcdc`), `src/ectt/cli/coverage_run.py` (`--probe-evidence`), `src/ectt/cov/mcdc.py` (`_skipped`) | **Probe logic:** `tests/tch/test_mcdc.py::test_the_probe_finds_the_compiler_limit` (fake compiler), `::test_a_failing_compiler_is_unknown_never_a_number`, `::test_no_limit_found_is_unknown`.<br><br>**Recorded evidence consumed:** `::test_recorded_real_probe_of_gcc_14`, `::test_recorded_probe_evidence_round_trips_through_from_dict`, `tests/cli/test_coverage_run.py::test_the_happy_path_plans_mc_dc_and_measures_from_the_fixture` (`max_conditions` 64 in the output), `tests/bld/test_crossbuild.py::test_mcdc_available_adds_the_flags_and_carries_the_plan` (the cross-build plan carries it).<br><br>**No substituted limit:** `src/` supplies no default number; without evidence the limit is unknown (`tests/tch/test_mcdc.py::test_a_failing_compiler_is_unknown_never_a_number`, `::test_no_limit_found_is_unknown`, and the no-evidence case of `tests/cov/test_mcdc.py::test_a_decision_over_the_probed_limit`).<br><br>**Gaps:** see the criterion table. |

## PLAN-001 §5.4 exit criterion mapping (recorded criterion)

> The probed effective condition maximum and limit-option availability are recorded per pinned backend as run
> evidence, and a decision exceeding the recorded maximum is unmeasured with that limit in its reason

| Criterion element | Evidence | Status |
|---|---|---|
| Probed maximum recorded per pinned backend as run evidence | `probe_condition_limit` has **no caller in `src/`** (only its definition and export): the product does not run the probe. `coverage-run` reads a hand-supplied `--probe-evidence` file and prints `max_conditions`. The probe record holds no compiler identity, so nothing ties it to the backend in use. The committed real evidence is one GCC 14.4.0 file (`tests/tch/fixtures/gcc-14.4.0-condition-limit.json`). | **PARTIAL** |
| Limit-option availability recorded | no code probes or records it | **NOT MET** |
| Exceeding decision is unmeasured | `test_a_decision_over_the_probed_limit` | met when probe evidence is supplied |
| With that limit in its reason | the reason code is `over_condition_limit`; the number is in the `detail` text ("... exceed the probed maximum of N"), which the HTML report prints after the code. **No test asserts the number.** | met in code, not tested |

## PLAN-001 §6.4 fixtures required before exit

| Fixture | Evidence | Status |
|---|---|---|
| Decision exactly at the maximum and one at maximum+1 | `limit64` / `limit65` captures, `test_real_condition_limit` | met for GCC 14.4.0 |
| Rebuild with a changed limit or threshold option whose earlier records must merge-invalidate | none found. The merger refuses runs whose condition data differ (`tests/cov/test_merge.py::test_condition_presence_mismatch_is_refused`, `tests/cov/test_property_mcdc_merge.py::test_a_condition_count_disagreement_is_refused_in_any_order`), but it compares no limit or option, and no fixture rebuilds with a changed one | **NOT MET** |
| Exceeded decision reads unmeasured with the recorded limit in its reason | as in the table above | limit number not asserted |

## Test run

Windows 11, Python 3.11.13, 2026-12-24.

- Clean worktree at `9a45e2a`: **74 passed, 0 skipped** — `tests/cov/test_mcdc.py` (13),
  `tests/cov/test_mcdc_mutation.py` (10), `tests/cov/test_gcc14_real_output.py` (3), `tests/tch/test_mcdc.py` (14),
  `tests/bld/test_crossbuild.py` (13), `tests/cli/test_coverage_run.py` (14), `tests/rep/test_html_mcdc.py` (7).
- `tests/cov/test_gcc14_o2_polarity.py`: 10 passed, same clean worktree.
- `tests/cov/test_property_mcdc_merge.py`: 6 passed, clean export of `9a45e2a`.
- `tests/cov/test_merge.py`: **26 passed**, clean export of `9a45e2a`.

## Honest limits

- No MC/DC was compiled in these runs. The evidence is committed GCC 14.4.0 output and a fake compiler.
- Without probe evidence an over-limit decision reads `no_condition_record` and no limit is stated.
- Without `--analysis` there is no decision inventory, so uninstrumented decisions are not named.
- GCC records nothing for some expressions and does not say why (`no_condition_record`: cause unknown).
- At `-O2` records are lost or merged; see `docs/user/mcdc.md`.
- The probe builds only an `&&` chain.

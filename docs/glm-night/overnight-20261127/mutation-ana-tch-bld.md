# Mutation-style test report — ana, tch, bld (lane A item A5, 2026-11-28)

Tests only; no `src/` edits landed. The runner is
`docs/glm-night/overnight-20261127/mutation_runner_ana_tch_bld.py` — the
mechanism copied from `docs/glm-night/overnight-20261122/mutation_runner.py`
(the original untouched), with the mutant set redirected at the
decision-extraction and MC/DC-gate code the 2026-11-27 answers build on:
`ectt/ana/decisions.py`, `ectt/tch/mcdc.py`, `ectt/tch/gating.py`,
`ectt/bld/crossbuild.py` and `ectt/bld/coverage_map.py`, judged by
`tests/ana`, `tests/tch` and `tests/bld`. Mutants are applied to a **temp
copy** of `src/` (never to the tree); the shadow tree wins via pytest's
`pythonpath` override plus `PYTHONPATH` (same mechanism as the 2026-11-21/22/23
runs). Baseline green before mutating; every `find` string verified to occur
exactly once in the real source before the run.

**Kill rate: round 1 — 19/20 (95%); round 2 — 20/20 (100%).** The one
survivor, `ANA-DEC-5` (drop the repeated-macro numbering in
`_conditions`), is **not** equivalent: without the `(part N)` numbering two
conditions of one decision can share the same expression text, defeating the
numbering contract the module documents. The remedy is the sanctioned one for
a tests-only item: a killing test was added
(`tests/ana/test_decisions.py::test_repeated_macro_conditions_are_numbered_never_ambiguous`,
a `BOTH(a, a)` case), and the mutant re-run dies.

## Seeded random boolean expressions (tests/ana/test_properties_seeded.py)

A generator builds a random `&&` / `||` / `!` expression from unique
parameter names (fixed seeds `[0, 1, 7, 42, 1337]` as test ids, no wall
clock) and knows exactly which conditions it planted, in source order, at
which negation-depth parity. The extractor must match that intent: count,
order, expression text and `negated` flag, plus `constant`/`macro` False
(planted conditions are plain parameters). A fixed deep expression
`(!(c0 && (c1 || !c2)) && !!c3)` exercises all three operators including
double negation. The seeded suite is also a killer: mutant `ANA-DEC-1`
(drop negation propagation) died on seed `[42]` in round 1.

## Per-mutant results (round 1, with the ANA-DEC-5 round-2 verdict)

| id | module | operator | killed by |
|---|---|---|---|
| ANA-DEC-1 | ana/decisions.py | drop negation propagation | test_properties_seeded: test_extracted_conditions_match_the_generator[42] |
| ANA-DEC-2 | ana/decisions.py | flip constant marking | test_decisions: test_decisions_match_every_gcc_record[mcdc] |
| ANA-DEC-3 | ana/decisions.py | swap leaf order | test_decisions: test_macro_and_constant_conditions_are_marked |
| ANA-DEC-4 | ana/decisions.py | flip macro detection | test_decisions: test_macro_and_constant_conditions_are_marked |
| ANA-DEC-5 | ana/decisions.py | drop repeated-macro numbering | round 1: SURVIVED (exit=0); round 2: killed by test_decisions: test_repeated_macro_conditions_are_numbered_never_ambiguous (added for it) |
| TCH-MCDC-1 | tch/mcdc.py | flip family gate (GCC only) | test_mcdc: test_gcc_14_gets_the_flags_and_the_stated_form |
| TCH-MCDC-2 | tch/mcdc.py | flip declaration gate | test_mcdc: test_gcc_14_gets_the_flags_and_the_stated_form |
| TCH-MCDC-3 | tch/mcdc.py | flip availability verdict | test_mcdc: test_gcc_14_gets_the_flags_and_the_stated_form |
| TCH-MCDC-4 | tch/mcdc.py | drop limit pass-through | test_mcdc: test_gcc_14_gets_the_flags_and_the_stated_form |
| TCH-MCDC-5 | tch/mcdc.py | flip probe instrumented verdict | test_mcdc: test_the_probe_finds_the_compiler_limit[2] |
| TCH-GATE-1 | tch/gating.py | flip version comparison | test_gating: test_mcdc_requires_gcc_14 |
| TCH-GATE-2 | tch/gating.py | flip unknown-family refusal | test_gating: test_mcdc_requires_gcc_14 |
| BLD-CROSS-1 | bld/crossbuild.py | drop MC/DC flags when available | test_multibuild: test_mcdc_evidence_is_forwarded_to_every_single_build |
| BLD-CROSS-2 | bld/crossbuild.py | flip availability gate in flag choice | test_multibuild: test_mcdc_evidence_is_forwarded_to_every_single_build |
| BLD-CROSS-3 | bld/crossbuild.py | drop version-evidence guard | test_crossbuild: test_mcdc_without_version_evidence_is_refused_never_guessed |
| BLD-CROSS-4 | bld/crossbuild.py | drop the MC/DC plan from the result | test_multibuild: test_mcdc_evidence_is_forwarded_to_every_single_build |
| BLD-MAP-1 | bld/coverage_map.py | flip working-directory match | test_coverage_map: test_an_absolute_name_is_resolved_through_the_recorded_working_directory |
| BLD-MAP-2 | bld/coverage_map.py | weaken ambiguity refusal | test_coverage_map: test_two_ambiguous_matches_are_refused |
| BLD-MAP-3 | bld/coverage_map.py | guess a basename match | test_coverage_map: test_windows_drive_letters_are_stripped_on_both_sides (the no-root refusal leg) |
| BLD-MAP-4 | bld/coverage_map.py | flip empty-unit-path guard | test_coverage_map: test_a_relative_name_matching_the_unit_path_is_selected |

## Notes and limits

- The mutant set is hand-written and bounded (20), not exhaustive: it targets
  the integrity-bearing decisions of the five modules (gates that must refuse,
  verdicts that must not lie, orders and parity that must be exact, evidence
  that must be passed on), not every branch of the three packages.
- `BLD-MAP-4`'s kill is coarse: flipping the empty-path guard makes every
  valid mapping refuse, so the first mapping test already dies — the guard's
  specific refusal message is not separately pinned (the reason string is).
- The run is deterministic; a repeat run produces identical verdicts.

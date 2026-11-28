# Mutation battery and seeded properties for the MC/DC code (B7, 2026-11-28)

Tests only; no src/ edits (queue rule). Two modules:

- `tests/cov/test_mcdc_mutation.py` — 9 hand-written mutants of the MC/DC
  contracts (the repo-established battery pattern: a mutant is a hand-written
  copy of one contract with a single seeded fault; the real implementation is
  the oracle; a mutant is killed when its outcome differs on the same probe,
  and a named refusal counts as an outcome). A second test pins every oracle
  outcome, so a probe that stops discriminating is visible as a test failure
  rather than a silent pass.
- `tests/cov/test_property_mcdc_merge.py` — seeded (`random.Random(20261128)`,
  4 runs × 5 merge orders) property tests over MC/DC condition records through
  the merge.

## Mutants and outcomes

| id | contract | seeded fault | probe outcome (oracle) | verdict |
|---|---|---|---|---|
| M1 | condition-record sanity gate (`mcdc._records`) | the covered/count consistency check is removed | inconsistent record → `refused:inconsistent_condition_record` vs fabricated statuses | KILLED |
| M2 | polarity restore (`mcdc._named`) | GCC's inverted directions are reported as-is (no `negated` undo) | restored `('b', True, False)` vs raw `('b', False, True)` | KILLED |
| M3 | ternary arm-swap rule (`mcdc._named`) | the swappable rule is dropped, raw directions restored | `(None, None)` vs `(False, True)` | KILLED |
| M4 | record-to-decision matching (`mcdc._match`) | two twin decisions and one record are paired greedily | both `ambiguous_record`, record unnamed vs one named with directions | KILLED |
| M5 | the probed limit boundary (`mcdc._skipped`) | `width >= max_conditions` instead of `>` | a 64-condition decision at the probed limit reads `no_condition_record` vs `over_condition_limit` | KILLED |
| M6 | threshold totals of an unmeasured result (`mcdc_totals`) | an unmeasured result reports a fabricated 0/4 total | `no_data` / `not_applicable` passes vs `fail` on the invented total | KILLED |
| M7 | condition presence in the merge (`merge._merge_conditions`) | not-covered sets are unioned instead of intersected | merged `4/3, nct=[]` vs `4/2, nct=[0]` | KILLED |
| M8 | direction wording (`html._DIRECTION_WORDS`) | `False` worded "never true" | page contains `not shown` and no `never` vs the opposite | KILLED |
| M9 | the certification MC/DC claim gate | any supplied result supports `mcdc_measured`, status unchecked | unmeasured result → `refused:claim_not_supported` vs claim written | KILLED |

All 9 mutants killed by their probes. Two probe defects were found and fixed
while building the battery (the probes themselves were wrong, never the code):

- the generated records lacked `function_name`, so no record ever matched a
  decision and the polarity/ternary/ambiguity probes compared two empty
  outcomes;
- the ternary probe's record was internally inconsistent (it was refused
  before the rule under test ran), and the merge-presence pin expected the
  condition `count` to sum over runs — it is per decision and equal across
  runs (a disagreement is `condition_count_mismatch`).

## Seeded properties

Generated condition records (`count = 2*terms`, random not-covered subsets,
`covered = count - |nct| - |ncf|`), 4 runs over a shared file layout, merged
in 5 orders (identity + 4 shuffles), seed 20261128:

- order independence: merged records, measured `McdcResult` totals and the
  exclusion set are identical across all orders;
- presence conservation: merged `count` equals `2*terms` (per decision, not
  summed), the not-covered sets are exactly the per-run intersections,
  `covered == count - |nct| - |ncf|` and never above `count`;
- quarantine: a crashed run stays excluded in every order.

Error cases (3): duplicated test id refused in every order; a condition-count
disagreement refused in every order; a covered-above-count record refused by
the reader before anything merges.

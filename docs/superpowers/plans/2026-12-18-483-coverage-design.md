# Coverage figures and collection design

Issue: https://github.com/suduli/embedded-c-unit-test-tool/issues/483
Reviewed base: `c6d8e0badcdb4143ba81d2b8786da07616e1380e` (current main).
Execution authorization: the owner requested review, criteria, design and implementation in this session. Criteria below remain proposed for owner acceptance; implementation does not imply owner acceptance.

## Claims reviewed

| Claim | Verdict and code evidence |
| --- | --- |
| Function and branch coverage missing | Confirmed for tree/report presentation. `cov/metrics.py` already calculates both; `rep/tree.py` only retains lines and drops branch/condition/function records. No new metric algorithm is required. |
| No percentages | Partly outdated: `gui/treepanel.py::_coverage` already displays a one-decimal percentage. HTML has no percentages. |
| HTML tables and ambiguous totals | Confirmed: `rep/html.py` has minimal inline CSS, emits empty Summary/Tests tables, and prints an unexplained `partial` flag. `cli/coverage_run.py` places MC/DC counts into the generic coverage row. |
| Covered source line with incomplete conditions | Confirmed presentation ambiguity, not incorrect line counts. `cov/justification.py` describes line execution and unexecuted blocks, not MC/DC. A condition not shown independently deciding an outcome must not be described as never true. |
| No gcov producer | Confirmed: `coverage-run` consumes captured evidence and `build-run` compiles/runs but never collects gcov JSON. Tree reads only documents under the environment results directory. |

The issue's exact gcovr comparison (11/11, 2/2, 6/6, 5/6) is reported evidence, not independently reproduced yet. Current code inspection validates the gaps without claiming that historical fixture was rerun.

## Proposed acceptance criteria

1. Project tree exposes independently labeled line, branch and function covered/total metrics, at unit/environment/project scope; function rows retain their own line metrics. Parent totals sum covered and total counts, never averages or duplicated function rows. Existing line coverage fields and filter semantics stay compatible.
2. Tree and HTML show one-decimal percentages next to raw fractions. Zero denominators or unavailable metrics show no data/not applicable, never fabricated 100%. Stale documents remain excluded; repeated executions merge records without duplicating denominators.
3. Coverage HTML distinguishes lines, branches, functions and MC/DC outcomes. Empty test tables become an explicit no-results explanation. Explain that run completeness and coverage completeness are separate. Preserve self-contained, escaped, deterministic HTML and existing result/report formats.
4. Annotated source keeps line-execution status and separately labels incomplete MC/DC on the affected line. Explain shown/not shown independence evidence; do not infer never true/false from MC/DC counters. Missing MC/DC remains unmeasured.
5. An opt-in `build-run --coverage` host GCC path instruments, executes, invokes matching gcov, validates its documents and publishes them beside results, so a project run in its normal environment results folder is discoverable without copying files. Preserve the existing noncoverage command and `coverage-run` evidence-only mode.
6. Producer uses argument lists and bounded subprocesses, records version/availability and errors, clears only its own stale artifacts on repeat attempts, and never reports failed collection as successful coverage. GCC below 14 keeps line/branch data with MC/DC unavailable. Compiler/gcov mismatch, missing tools, build failure, timeout and no emitted documents have explicit outcomes.
7. Focused regression tests and real GCC 14.2 compile/run/gcov integration pass. Full regression, lint and type checks run before final commit; unavailable checks remain explicitly unverified. Desktop/report screenshots precede any browser interaction and include both themes where possible.

## Proposed design decisions

- Reuse `cov.metrics` definitions: lines executed iff count > 0; branches taken iff count > 0; functions executed iff execution_count > 0. Branch coverage includes the backend's recorded arcs, with no new gcovr filtering policy.
- Retain the legacy tree line fields and add separate branch/function counters. Merge current gcov records before deriving totals, retaining condition evidence for annotation. Avoid changing the serialized report model merely to add presentation data.
- Add optional typed metric data to the HTML renderer, supplied by `coverage-run` from its mapped unit only. Generic archived report rows retain their original unspecified metric meaning; the coverage-run path labels its MC/DC explicitly.
- Show a separate MC/DC annotation indicator rather than redefining line coverage or its denominator.
- Extend the real host execution path, not the planning-only `coverage-run`, for collection. Coverage is opt-in; probe actual GCC/gcov capability, instrument with `--coverage` plus condition coverage where supported. Store fresh artifacts in the existing run output boundary and surface collection errors without discarding test results.
- No automatic merge or deployment. Leave #483 open for owner acceptance.

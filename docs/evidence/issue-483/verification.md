# Issue #483 verification

Tracker: [#483](https://github.com/suduli/embedded-c-unit-test-tool/issues/483).
Base: `c6d8e0badcdb4143ba81d2b8786da07616e1380e`.
Branch: `codex/fix-483-coverage`.
Runtime: Windows, Python 3.11.13, GCC/gcov 14.2.0, PySide6.

## Acceptance status

Implementation review: **PASS** after fixes and independent targeted rechecks.
Owner acceptance: **PENDING**. This change does not close the issue or merge the PR.

The [claim review, proposed criteria and design](../../superpowers/plans/2026-12-18-483-coverage-design.md)
preceded implementation. The owner's instruction in this session authorized implementation;
the proposed criteria are not represented as a separate owner acceptance decision.

## Verification results

| Check | Result |
| --- | --- |
| Baseline focused coverage/report/tree checks | 740 passed |
| Final full regression with coverage | **5371 passed, 11 skipped**, 7 warnings; exit 0; **95.68% line coverage** against an 80% gate; 233.75 seconds |
| `python -m ruff check src tests` | PASS |
| `python -m mypy src` | PASS, 253 source files |
| `python design/trace/plan_check.py` | PASS |
| `python design/trace/trace_check.py` | PASS, 345/345 in-scope requirements allocated |
| `git diff --check` | PASS |
| Independent affected-surface review | PASS; 32 targeted checks, then 39 checks including the legacy attribution regression |
| Final shortened GUI headings | 22 model/theme checks passed and screenshots inspected |

Full command:

```powershell
python -m pytest -q -p no:cacheprovider -o faulthandler_timeout=300 --cov=ectt --cov-report=term --cov-fail-under=80
```

The first full regression found three failures: a literal producer message, missing
command-reference documentation, and a genuine legacy function-name attribution
regression. All were resolved before the final full run. The legacy test was kept
unchanged. The final run also emitted a libclang destructor shutdown diagnostic
after pytest reported success; the process still exited 0. Skips are not passes.

## Real compiler evidence

The producer tests compile and execute a generated harness with GCC 14.2, invoke
gcov 14.2, parse the newly emitted JSON and verify both tree and per-line annotation
discovery under the environment results directory. They also cover repeated-run
freshness, failed builds/collection, unavailable or malformed tools, version mismatch
and pre-14 flag behavior. The pre-14 path uses recorded probe responses; it was not
verified with an installed older GCC.

A separate real short-circuit program produced 4 branch arcs with 3 covered, 3/4
MC/DC outcomes, 3/3 executed unit lines and 3/3 executed functions. The tree displayed
100.0% lines, 75.0% branches and 100.0% functions; the generated HTML labeled MC/DC
as 75.0%, with complete decision inventory but incomplete outcome coverage and a
separate source indicator. This illustrates why line coverage cannot imply MC/DC.

The issue's original gcovr comparison (11/11, 2/2, 6/6, 5/6) was not independently
rerun. No claim of gcovr parity beyond the existing backend definitions is made.

## Visual evidence and limits

These are real Qt widgets rendered offscreen on Windows with Segoe UI loaded;
both screenshots were inspected. They verify the new headings, percentages and
theme presentation, not mouse interaction on a physical desktop.

![Tree in dark theme](tree-dark.png)

![Tree in light theme](tree-light.png)

The standalone HTML is covered by renderer/CLI, escaping, determinism and empty-state
tests and was generated from real compiler evidence. Browser layout and responsive
rendering were **NOT RUN**; no browser was launched in this screenshot-first task.
Existing compiler subprocess timeout policy is unchanged; new version/gcov subprocesses
are bounded at 30 seconds. Crash/timeout/incomplete runs conservatively publish no
aggregate coverage. Line/branch environment settings currently use the same producer
as MC/DC, which includes condition data when GCC supports it.

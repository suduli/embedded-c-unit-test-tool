# W01 review findings checked against main (#438), 2026-12-12

Decided by the advisor under the owner's delegation. Report only: no old patch was applied and the review
package was only read. The review was pinned to `0e1accd`; `main` is now 40-odd commits later.

**How:** each of the 14 candidate changes was read, then its problem was tried on current `main` with the real
code (and GCC where C is generated). Only what was run is called confirmed.

## Result

| Candidate | What it changes | On main today | Issue |
|---|---|---|---|
| W01-C2-R02 | huge line number in a result record | **Fixed** by [#417](https://github.com/suduli/embedded-c-unit-test-tool/pull/417): a 5000-digit number is refused by name | none |
| C3-A uut-call | no expected result, no arguments | **Still a problem:** a call with no expected result does not compile under `-Wall -Wextra -Werror` (unused variable). The no-argument call is fine apart from that | [#453](https://github.com/suduli/embedded-c-unit-test-tool/issues/453) |
| C3-B dispatch | route commands through the dispatcher | **Superseded:** every command is registered in `default_dispatcher`; `tests/cli/test_entry_point.py` checks it | none |
| C3-C transaction | write harness and stubs all-or-nothing | **Still a problem:** the candidate's own test fails on main; `harness.c` stays when the stubs write fails | [#454](https://github.com/suduli/embedded-c-unit-test-tool/issues/454) |
| C3-R01 target-tolerance | tolerance must be finite | **Still a problem:** negative tolerance is refused, but `1e999` is accepted and any result passes (run with GCC) | [#456](https://github.com/suduli/embedded-c-unit-test-tool/issues/456) |
| C3-R02 diagnostic-escaping | quotes in the expected value | **Different design:** main refuses such a value by name (`unsafe_uut_expected`); no broken C results. Allowing quotes would be a feature | none |
| C3-R09 cli-input-shapes | check JSON input shapes | **Partly:** wrong top-level types are named, but `{"t":5}` gives "'int' object is not iterable" and `{"t":[1]}` is accepted | [#457](https://github.com/suduli/embedded-c-unit-test-tool/issues/457) |
| C3-R09B numeric-domains | line ranges 1-based and non-empty | **Still a problem:** `[5,1]` and `[0,3]` are accepted by `cbt-impact`. (Held by the review pending an owner approval that was not given.) | [#455](https://github.com/suduli/embedded-c-unit-test-tool/issues/455) |
| D-C3-03, D-C3-08, D-C3-11 | current-generation admission, strict comparator, runtime float checks | **Not on main, by design:** new admission features of the held persistent-suite work (A04–A07), not defects | none |
| A01, A02, A03 | lineage preflight, frozen case binding, bound-case preview | **Not on main:** new modules, not defects; they still apply cleanly | none |

## Limits

- Of the patch order given by the package, 4 of 13 patches still apply to `main` (D-C3-03, A01–A03); the rest
  conflict because the same code has since changed.
- The tolerance and compile checks used a small harness written for the probe, not a full generated harness.
- Windows-only and Linux-only behaviour was not compared.
- The full candidate was not re-reviewed; verdicts above are for the problems named, not for the patches' other
  content.

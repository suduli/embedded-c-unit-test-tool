# Project 5 progress

| Task | Issue | Branch | PR | State | Next step |
|---|---|---|---|---|---|
| 0.1 | | | | #479 (PR 490) and #494 (PR 509) are not merged | Phases 2, 3 and 7.1 are blocked |
| 0.2 | | main | | 5466 passed, 11 skipped, 1 failed: `test_a_killed_run_keeps_the_results_of_finished_tests` (passes alone); Python 3.11, GCC 14.2 | |
| 1.1 | #508 | docs/508-readme-status | 510 | draft, CI green | review |
| 1.3 | #211 #212 | docs/211-licence-wording | 511 | draft, CI green | review |
| 1.5 | #496 #332 | test/496-tree-coverage | 512 | draft, CI green; both confirmed | review |
| 4.1 | #498 | feature/498-analysis-cache | 513 | draft | review |
| 4.2 | #499 | feature/499-parallel-parse | 514 | draft, stacked on 513 | merge after 513 |
| 1.4 | #376 | chore/376-board-proposal | 515 | this branch | run the script |
| 1.2 | #304 | docs/304-verification-notes | 516 | draft; GUI-02..08, COV-06, COV-10 | review the PARTIAL calls |
| 4.3 | #17 | perf/17-nfr040-measure | 518 | draft; NFR-040 met (2.6 s) | accept or drop the SRS commit |
| 4.4 | #500 | spike/500-reparse | 521 | draft; not wired in | review |
| 4.5 | #501 | feature/501-fallback-navigation | 523 | draft; window part waits on 509 | conflicts slightly with 514 |
| 4.5 | #502 | | | tried: PyPI has no libclang above 18.1.1, pin unchanged; suite 5469 passed | close or wait for a wheel |
| 4.6 | #505 | feature/505-build-run-sanitize | 520 | draft; checkbox waits on 509 | review |
| 4.7 | #503 #504 | | | skipped: NFR-040 is met | |
| 4.8 | #506 | feature/506-clang-mcdc | 522 | draft; reader only | decide on the host config |
| 4.9 | #388 | feature/388-mcdc-text-pdf | 519 | draft | confirm D10 |
| 5.1 | #476 | docs/476-d1-plan | 517 | plan only, stopped | answer its questions |
| 6.1 | #113 | feature/113-reqif-test-links | 524 | draft; the note was wrong, links already round-trip | review |
| 6.2 | #165 | feature/113-reqif-test-links | 524 | draft; no adapter, per-tool search recorded as not confirmed | supply vendor format documents |
| 6.3 | #48 #49 #50 | feature/50-targeted-generation | 528 | draft; CBMC not run; struct parameters still refused | decide the test case format |
| 6.4 | #72 | feature/72-cortex-m-link | 525 | draft; real link test ran in CI | review |
| 6.5 | #44 #121 #122 | feature/44-toolchain-image | 526 | draft; image and workflow never run | run docker build once |
| 6.6 | #45 | feature/45-proprietary-templates | 527 | draft; untested templates, no Green Hills | try on a licensed compiler |
| 6.7 | #77 #78 | docs/77-ext-human-checks | 533 | draft; also changes `sec/untrusted.py` | run the checklists (needs 525) |
| 7.1 | #175 | | | blocked on PR 509 | |
| 7.2 | #176 | feature/176-optional-components | 530 | draft | review |
| 7.3 7.4 | #12 #169 #177 | feature/169-portable-build | 535 | draft; build script never run, no Nuitka comparison | decide the build tool licence |
| 7.4 | #169 | fix/169-package-data | 536 | draft; found while reviewing | review |
| 7.5 7.6 | #170 #171 #173 #174 | feature/170-release-identity | 534 | draft; #172 document written, removal not demonstrated | demonstrate TOOL-INS-070 |
| 8.1 | #197 | feature/197-credential-storage | 531 | draft; no real store written | review |
| 8.2 8.3 | #146 #147 #148 | feature/146-provider-seam | 532 | draft | merge before the rest of 8 |
| 8.2 rest | #149 #150 #151 #159 #160 | feature/149-ai-foundation | 537 | draft, stacked on 532; engine only, fake provider, no product build/run port | merge after 532 |
| 8.4 | #153-#158 | feature/153-ai-features | 538 | draft, stacked on 537; no window or CLI, fake provider | merge after 537 |
| 8.5 | #507 | feature/507-ai-benchmark | 539 | draft, stacked on 538; no model run; acceptance criteria not approved | approve criteria |
| 9.1 | #183 #187 #188 #189 | feature/183-no-overclaim | 529 | draft; classification left OPEN | review |

## Waiting on the owner

- Review and merge PR 490, then PR 509: that unblocks Phases 2 and 3 and task 7.1.
- #469 rotate API keys.
- D10 (PR 519) replaces the recorded decision of 2026-12-11; confirm.
- D11: approve the D-1 plan (PR 517) before any code.
- NFR limits (PR 518).
- Delete the throwaway branch `probe/506-clang-mcdc` (left in place).
- May a GPL/AGPL build tool with an output exception (PyInstaller, Nuitka) be installed to make releases?
- #50: CBMC needs one value per parameter, so struct parameters need a change to the test case format.
- TASKING and Green Hills compiler options need the vendors' current manuals.
- #152, #161 and #182 wait on you.

## Merge check

A throwaway merge of 490 and 509-539, never pushed, passed: 5915 passed, 14 skipped, coverage 96.00 %,
ruff, mypy, plan_check and trace_check clean. It predates the last 538/539 fix.
Conflicts, each resolved by keeping both sides: 523 with 513/514 (`cli/analyze_command.py` imports),
531 and 536 with 509 (`pyproject.toml`). Stacks: 514 on 513; 533 needs 525; 537 on 532, 538 on 537, 539 on 538.

Merge the stacks (513, 514) and (532, 537, 538, 539) with a merge commit, not squash, and check that
each child PR's base is `main` before merging it. 533 already targets `main`.

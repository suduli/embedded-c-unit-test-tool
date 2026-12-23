# Project 5 progress

| Task | Issue | Branch | PR | State | Next step |
|---|---|---|---|---|---|
| 0.1 | | | | #479 (PR 490) and #494 (PR 509) are not merged | Phases 2, 3 and 7.1 are blocked |
| 0.2 | | main | | 5466 passed, 11 skipped, 1 failed: `test_a_killed_run_keeps_the_results_of_finished_tests` (passes alone); Python 3.11, GCC 14.2 | |
| 1.1 | #508 | docs/508-readme-status | 510 | draft, CI green before the last commit | review |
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

## Waiting on the owner

- Review and merge PR 490, then PR 509: that unblocks Phases 2 and 3 and task 7.1.
- #469 rotate API keys.
- D10 (PR 519) replaces the recorded decision of 2026-12-11; confirm.
- D11: approve the D-1 plan (PR 517) before any code.
- NFR limits (PR 518).
- Delete the throwaway branch `probe/506-clang-mcdc` (left in place).

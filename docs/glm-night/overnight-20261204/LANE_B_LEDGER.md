| item | state | commit | est tokens | cumulative | notes |
|---|---|---|---|---|---|
| B3 | DONE | this commit | ~45k | not metered (no ZAI counter in this session) | Corrected 'why' texts: divergent 1 and 2, mcdc repeated 1, mcdc and2 1, mcdc nested 0 (wrong (1,0,0) witness), coupled 0 and 3 (false claim that flipping c in (0,1,1) keeps the outcome). Values unchanged (captured against GCC). New tests/cov/test_corpus_witnesses.py checks every named witness vector against its expression plus two error cases. Three SECOND-PASS rows for expected-value questions. |
| B1 | PARTIAL | this commit | ~110k | not metered | Sample chain (unit.c, dep.c, driver.c) run through libclang analysis, Docker gcc:14 capture (two runs), coverage-run measurement, merge, HTML. Harness generation ran; compile and host run of the harness and stubs NOT done (F4, F5, F7, F8). Nine findings in e2e-findings.md. 8 tests pass without Docker. |
| B2 | (superseded below) | - | - | - | Earlier NOT STARTED row, superseded by the DONE row. |
| B5 | NOT STARTED | - | 0 | not metered | Not started: 05:30 stop rule. |
| B4 | NOT STARTED | - | 0 | not metered | Not started: 05:30 stop rule. |
| B2 | DONE | this commit | ~60k | not metered | Optional modified_copies record in ReportModel (JSON + digest) and an HTML section 'Modified copy tested'. Reports without it are unchanged (test checks bytes). Plain data only; rep does not import gen. 6 new tests in tests/rep/test_modified_copy.py (happy path, round trip, tamper, 3 refusals). Caller wiring is a second-pass row. |

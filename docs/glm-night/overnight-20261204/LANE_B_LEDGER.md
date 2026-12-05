| item | state | commit | est tokens | cumulative | notes |
|---|---|---|---|---|---|
| B3 | DONE | this commit | ~45k | not metered (no ZAI counter in this session) | Corrected 'why' texts: divergent 1 and 2, mcdc repeated 1, mcdc and2 1, mcdc nested 0 (wrong (1,0,0) witness), coupled 0 and 3 (false claim that flipping c in (0,1,1) keeps the outcome). Values unchanged (captured against GCC). New tests/cov/test_corpus_witnesses.py checks every named witness vector against its expression plus two error cases. Three SECOND-PASS rows for expected-value questions. |

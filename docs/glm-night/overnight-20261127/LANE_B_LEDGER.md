# Lane B ledger — overnight 2026-11-27 (run started 2026-11-28 23:19 +0530)

| item | state | commit | est tokens | cumulative | notes |
|---|---|---|---|---|---|
| setup | DONE | (worktree) | 60k | 60k | worktree `../wt-night-27b` branch `glm-night/20261127-b` from main a59e257 (queue was written against 3be82a9; main moved by #200 tracker refresh only — assumption noted). venv + `-e ".[dev]"` ok, 4075 tests collected. |
| B2 | DONE | (pending) | 160k | 220k | Corpus at tests/cov/corpus/ (12 files): C cases + hand-computed expectations written before any capture (mcdc captured on the real gcc:14 fixture, 12/30 outcomes; matrix/nested_full/coupled/divergent pending), loader/validator with named CorpusError reasons, README with capture commands; tests in test_mcdc_corpus.py: registry, known-answer, pending-state, capture-activation (skips until Docker), 4 error cases. The validator caught two expectation slips of mine while writing (divergent covered arithmetic; macro expression is spelled BOTH(a, b) by the analyzer) — the known-answer mechanism works. Docker down all run → fresh captures in SECOND_PASS_B. |

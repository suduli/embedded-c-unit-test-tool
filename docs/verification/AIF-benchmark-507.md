# AI benchmark on a fixture set (#507)

2026-12-24. Run with `python tools/ai_benchmark.py` on Windows, MinGW GCC 14.2.0.

12 functions in `tools/ai_fixtures`, each with a baseline input that leaves lines uncovered (33 lines
in all).

## Results

| Provider | build rate | coverage gain | rejection rate |
|---|---|---|---|
| built-in fake (`fake@1`) | nothing proposed | 0.0 | 1.0 |

The fake provider returns a hash, never a test case, so these figures check that the script runs.
**They say nothing about any model.** No local or hosted model was run; that needs the owner's choice
of provider, and a remote one also needs `--allow-remote`.

## Limits

- The metrics are for test-case generation on integer functions only. Stub bodies, explanations,
  names, links and typed decisions are not scored.
- A case is data, so "build rate" is the share of proposed cases whose inputs fit the function, not a
  compile of generated code.
- Coverage is gcov line coverage; branch and MC/DC gain are not scored.
- One attempt per function. Temperature and seed are the defaults.
- A `--provider module:factory` module runs as ordinary Python on your machine; use one you trust.

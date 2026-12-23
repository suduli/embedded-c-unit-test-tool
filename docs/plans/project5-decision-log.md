# Project 5 decision log

| Date | Issue | Choice | Reason |
|---|---|---|---|
| 2026-12-24 | all | Section 1 of the plan was blank: every decision uses its recommended default | plan rule |
| 2026-12-24 | all | Two reused worktrees (`p5-slot-a`, `p5-slot-b`), each with its own `.venv`, switching branch after a push | at most 3 active worktrees; #494 holds one |
| 2026-12-24 | all | Progress file and this log live only on the #376 branch | every PR editing them would conflict |
| 2026-12-24 | all | No issue comments, although the project rules ask for progress on the issue | the plan forbids comments; each PR body carries `Refs #N` and evidence |
| 2026-12-24 | #498 | Cache entries also check every included file and the header names on the include path | the planned key would return stale results after a header edit |
| 2026-12-24 | #498 | No `--no-cache` option | deleting `cache/` does the same |
| 2026-12-24 | #499 | Up to 8 processes, only from 8 entries; spawn on every platform | process start cost; memory per libclang index |
| 2026-12-24 | #17 | Extend `tools/bench/` instead of adding `tools/perf/` | the benchmark already exists |
| 2026-12-24 | #508 | The dated per-component count table became a capability table | counts went stale; live counts are on the board |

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
| 2026-12-24 | #505 | A sanitizer report fails the test even after a pass | leaks are reported at exit |
| 2026-12-24 | #506 | A shown condition counts both outcomes, others none; form `unique_cause_short_circuit` | Clang records one bit per condition |
| 2026-12-24 | #501 | Fallback symbols go in the command output, not the analysis model | navigation only |
| 2026-12-24 | #506 | Probed the real export on a CI runner through a branch with a failing test | no Clang on this machine |
| 2026-12-24 | #165 | No adapter without a vendor document that gives the layout | a guessed format would look supported |
| 2026-12-24 | #45 | Templates are labelled untested; a kind of coverage list may be empty | no licensed compiler here |
| 2026-12-24 | #44 | Base image is Debian trixie, not bookworm | MC/DC needs GCC 14 |
| 2026-12-24 | #122 | The CI example caches neither pip nor generated harnesses | pip cache fails without a requirements file; a restored harness is refused after a signature change |
| 2026-12-24 | #197 | keyring is an optional extra; with no secure store the product refuses, never plain text | D14 |
| 2026-12-24 | #147 | Fake provider only, off by default, no network client | plan rule |
| 2026-12-24 | #169 | Nothing installed for packaging; script written and left unrun | GPL/AGPL build tools are the owner's call |
| 2026-12-24 | #149 | AI provenance is an append-only JSON Lines file; a request is recorded before it is sent | an unrecorded send must be impossible |
| 2026-12-24 | #149 | AI case ids start `ai.`; `resolve()` needs `allow_remote` for a remote provider | AI cases must not read as generated ones; off by default |
| 2026-12-24 | #154 #155 | Nothing expected is taken from a reply; a stub body with control characters or unbalanced braces is refused | the reply is untrusted input |
| 2026-12-26 | #144 | `trace-matrix` gives no matrix while it can tell a result is missing, rather than lowering a verdict; after a source rename it cannot tell | a verdict is the worst outcome of the executed tests, so a dropped failure can leave `pass` |
| 2026-12-26 | #143 | A unit with no test makes a report partial | an untested unit must not read as covered by a complete report |
| 2026-12-26 | #140 | No control-flow view without a graph provider | TOOL-PAR-070 is deferred; an invented graph would mislead |
| 2026-12-26 | #135 | `.tests` gains optional `stubs.<name>.expect_args` and `expected.call_order`; `schema_version` stays 1 | plan 3.3 asks for both; left out when empty, so existing files and digests do not change; older versions refuse the new `.tests` keys, but drop `expect_args` from a CSV |
| 2026-12-26 | #142 | A justification binds to what the unit was compiled from, not to its source file alone | code compiled differently must not stay justified |

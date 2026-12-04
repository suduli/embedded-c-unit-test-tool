# Lane A summary — overnight 2026-11-29 (executed 2026-11-29 to 2026-12-04)

Branch `glm-night/20261129-a`, worktree `wt-night-29a`, branched from local
`main` bb538f8 (the queue header named 2e079ad; `main` had moved one docs
commit — the queue files themselves — and the setup block says branch from
`main`, so the run branched from bb538f8). All commits are unpushed, as the
queue requires. No lane-B file was touched at any point (lane B owns
cov/rep/prj, docs/user and docs/proposals); no cross-lane merge was needed.

## Counts per state

| state | count | items |
|---|---|---|
| DONE | 5 | A1, A2, A3, A4, A5 |
| SECOND-PASS | 0 | — |
| PARTIAL | 0 | — |
| SKIPPED (docker) | 0 | — (Docker was up for every check) |
| SKIPPED (dep) | 0 | — |
| (setup/baseline) | — | housekeeping rows in the ledger |

Tip at summary time: the commit that carries this summary; the item
commits are 4ff0dae (A1), 7b64e84 (A2), 9795730 (A3), d62a195 (A4),
10bc87a (A5), each followed by a ledger-row commit.

## What each item did

- **A1 — top-level `const`/`volatile` in the analysis model (schema 1.7).**
  `GlobalVariableModel` and `ParameterModel` record the declaration's own
  top-level qualifiers (serialized only when True; the reader refuses a
  non-boolean qualifier field fail-closed with `invalid_qualifier_field`);
  an array declaration records the element's qualifiers, because in C a
  qualifier in an array declarator qualifies the elements. The type graph
  stays qualifier-free — the builder now strips top-level const **and**
  volatile, a residue GCC caught as a duplicate specifier when both
  spellings met in one translation unit. Generation applies the
  qualifiers at spelling time (prefix for a base type, after the star for
  a pointer). Schema file published, the mig format spec moved to 1.7, the
  interchange reference regenerated, three version pins moved with the
  bump.
- **A2 — by-value aggregates without `headers=`.** The stub generators emit
  the full definitions a by-value signature needs from the model (members,
  enumerators with their recorded values, anonymous aggregates behind a
  typedef), dependency-ordered; anything the model cannot define is
  refused **by name** before anything is emitted
  (`UnsupportedByValueTypeError`), never as C that does not compile.
- **A3 — the generated cases call the UUT.** A case may declare a
  `UutCall`; the harness resolves it against the exposed function's
  *spelled* signature, so the call and the declaration cannot drift, and
  the result comparison is reported through `ectt_fail` as a FAILURE
  record. Scalar scope on purpose (the protocol's number token carries
  integer scalars); other cases are refused by name. The note records
  exactly what worked before: the cases programmed stubs and checked
  call counts, but the case body was empty.
- **A4 — the CLI run path publishes the MC/DC detail.** `coverage-run
  --html <path>` writes the HTML report with the per-decision detail from
  the `McdcResult` the same run measured; unmeasured renders its reason.
  **PDF and text reports are untouched** (owner decision, 2026-11-29).
- **A5 — one catalogue.** `default_catalogue` registers the six engine
  operations with their arguments as data; the generated parser and the
  commands' own parsers read the same spec; names, arguments, defaults and
  exit codes are unchanged.

## Evidence

Every compile check ran in the local `gcc:14` image (`--pull never`, no
network, a fresh temp directory as the only mount, `-std=c99 -Wall -Wextra
-Werror`):

| check | result |
|---|---|
| A1: UUT + plain harness + static-exposure harness (definitions and externs in ONE TU — the finding's conflict site) | all three compile with no diagnostic |
| A2: shapes unit (nested struct, union with array member, enum, anonymous typedefs) + headerless programmable stubs | compile, link against a caller, program runs `EXIT=0` |
| A3: generated harness with `uut.pass` and `uut.fail` | links and runs: `RESULT uut.pass pass` / `FAILURE uut.fail result 99 5 ectt-generated 1` / `RESULT uut.fail fail` |

The captured A3 stream is committed as a fixture
(`tests/gen/fixtures/gcc14/uut-cases-run.txt`, the commands in that
directory's README) and is read by the **real** host reader
(`ectt.exh.runner._parse_result_stream`), so the suite needs no Docker.

## Shared-file changes needed (for the owner)

None from this lane: every item stayed inside its allowed paths, and no
owner decision was taken. The open decisions the queue names (how
incomplete -O2 MC/DC counts are treated, which mechanism replaces the
call-wrap seam, MC/DC sections in the PDF and text reports, the JUnit
hostname digest, ADR-007, SRS-Q9) are untouched — A4 explicitly leaves
the PDF and text reports alone.

## Final gate output (at the summary tip)

```
pytest:      4267 passed, 6 skipped, 2 xfailed   (rc=0)
ruff:        All checks passed!                  (rc=0)
mypy:        Success: no issues found in 206 source files
plan_check:  PLAN check passed: 347 requirements; 345 unique primary allocations;
             191 packages; 642 person-weeks; dependency lower bound 52 weeks
trace_check: OK: every in-scope requirement is allocated and the design graph
             is well formed (rc=0)
```

Baseline at the branch point (re-established on bb538f8): 4212 passed,
6 skipped, 2 xfailed — matching the queue header exactly. Net tests this
run: +55.

Notes: no ZAI usage counter was available in this harness, so the 1,450k
token stop rule was ignored per the queue's own instruction; the clock stop
(05:30) was not reached. Docker Desktop was down when the session resumed
on 2026-12-04 and was started locally for the compile checks; the scratch
logs (gate*.log, pytest-baseline.log, …) are untracked in the worktree
root and deliberately not committed.

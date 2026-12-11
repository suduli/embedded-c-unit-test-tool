<!--
SPDX-License-Identifier: Apache-2.0
-->

# DRAFT: Command reference

> **Status: DRAFT** - authored for WP-CORE-07. This page describes only what
> exists in the code today; anything planned is marked **not yet available**.
> The final wording is the owner's decision.

Run a command as `python -m ectt.cli <command> <options>`. A shorter `ectt`
program is **not yet available**: the package installs no console script.

- `python -m ectt.cli --help` lists the commands.
- `python -m ectt.cli --list-commands` prints their names only.
- `python -m ectt.cli <command> --help` lists one command's options.

Every command also accepts `--target-id` (the session id of the operation it
addresses); only `operation.cancel` has a use for it.

Where an option says JSON, pass the JSON text itself as the argument. Where it
says path, pass a file path. Results are printed as JSON.

## Exit codes

| code | meaning |
|---|---|
| 0 | success |
| 1 | tool error: bad input, refused operation, or no executor |
| 2 | command-line usage error |
| 10 | tests ran and at least one failed |
| 11 | coverage threshold not met |

## `generate-harness`

Write a unit's harness and external stubs into an output root.

| option | required | value |
|---|---|---|
| `--analysis` | yes | path to the analysis model JSON |
| `--unit` | yes | the unit's path as the analysis model records it |
| `--output` | yes | output root directory (confined, marked, regenerable) |
| `--stubs` | no | JSON list of `{"name", "return_type", "parameters": [[type, name], ...]}` for external direct callees |
| `--headers` | no | JSON list of user headers that declare the stubbed types |

## `host-run`

Run a recorded suite on the host, only if host and target plans match.

| option | required | value |
|---|---|---|
| `--profile` | yes | path to the stored host profile JSON |
| `--host-plan` | yes | JSON: `{case_digests, generated_code_digest, config}` |
| `--target-plan` | yes | the same shape, for the target |
| `--record` | yes | path to the stored suite record JSON |
| `--root` | yes | project root the record was written against |
| `--current` | yes | JSON object of test id to current content digest |
| `--run-label` | yes | single-token label naming this run |
| `--timeout` | no | per-test timeout in seconds (default 30) |
| `--argv-prefix` | no | JSON list put in front of the executable (interpreter stubs) |

## `coverage-run`

Plan and measure MC/DC-aware coverage for one unit. It does not build or run
anything; it reads a gcov document you captured.

| option | required | value |
|---|---|---|
| `--config` | yes | built-in toolchain configuration name (`gcc`, `clang`) |
| `--source` | yes | the unit's path as the analysis model records it |
| `--gcov` | no | path to a captured gcov JSON document |
| `--analysis` | no | path to the analysis model JSON with the unit's decisions |
| `--version-text` | no | captured `<compiler> --version` output |
| `--probe-evidence` | no | path to a recorded condition-limit probe JSON |
| `--html` | no | write the HTML report with per-decision MC/DC detail here |

## `cbt-impact`

Map a source diff to the affected constructs.

| option | required | value |
|---|---|---|
| `--diff` | yes | JSON list of `{path, old_digest, new_digest, ranges}` |
| `--extents` | yes | JSON object of path to `{function: [first, last]}` |

## `cbt-subset-run`

Run selected tests of a recorded suite.

| option | required | value |
|---|---|---|
| `--record` | yes | path to the stored suite record JSON |
| `--root` | yes | project root the record was written against |
| `--current` | yes | JSON object of test id to current content digest |
| `--select` | yes | comma-separated test ids |
| `--run-label` | yes | single-token label naming this run |
| `--timeout` | no | per-test timeout in seconds (default 30) |
| `--argv-prefix` | no | JSON list put in front of the executable |

## `cbt-compare-runs`

Compare a run against a baseline.

| option | required | value |
|---|---|---|
| `--baseline` | yes | JSON object of test id to outcome |
| `--current` | yes | JSON object of test id to outcome |
| `--coverage-baseline` | no | JSON metric to `{covered, total}` for the baseline |
| `--coverage-current` | no | the same for the current run |

## `cbt-minimize-suite`

Compute the smallest suite that loses no coverage.

| option | required | value |
|---|---|---|
| `--coverage` | yes | JSON object of test id to list of constructs |

## `project-check`

Report stored references that no longer resolve (source roots and the output
root). Exit code 0 when nothing required is missing, 1 otherwise; the report is
printed either way. Checking requirement and configuration references is
**not yet available**.

| option | required | value |
|---|---|---|
| `--root` | yes | project root directory |

## `archive-export`

Write a self-contained record of one verification run and print its id. The
project manifest is the configuration section; the other sections are included
when you pass them. One test-cases file per record; collecting a whole project's
cases is **not yet available**.

| option | required | value |
|---|---|---|
| `--root` | yes | project root directory |
| `--out` | yes | archive record file to write |
| `--results` | no | result set JSON file |
| `--test-cases` | no | test cases YAML file |
| `--coverage` | no | JSON file: list of `{unit, covered, total}` |

## `archive-verify`

Report whether this tool version can reproduce a record. Exit code 0 when the
verdict is `reproducible`, 1 otherwise (`corrupt_record` or
`tool_version_mismatch`); the verdict is printed either way.

| option | required | value |
|---|---|---|
| `--archive` | yes | archive record file to check |

## `version`

Print the tool version, build id, Python version and runtime dependency versions
as JSON. The build id is `unset` unless the build recorded `ECTT_BUILD_ID`.

## `analyze`

```
ectt analyze --compdb build/compile_commands.json --root . --output ../ectt-out
```

Analyse every `.c` entry of a compilation database and write `analysis.json`
into the output directory, which must be outside the project root.

A file that cannot be analysed is recorded in the model as failed and the others
continue; the exit code is then 1. Entries that are not `.c` files, and a second
entry for a file already analysed, are listed as skipped. The compiler named in
the database is never run. If your sources include headers such as `<stdint.h>`,
add `--system-headers-from gcc` (or your cross compiler): that compiler is run to
ask where its headers are.

| option | required | value |
|---|---|---|
| `--compdb` | yes | `compile_commands.json` to read |
| `--root` | yes | project root; every source must be inside it |
| `--output` | yes | directory outside the project for `analysis.json` |
| `--system-headers-from` | no | compiler to ask for its header folders (it is run) |

## `compiler-check`

Report whether `gcc` and `clang` are on the PATH and which version each states,
as JSON. Each is `found`, `missing` or `unreadable`. Nothing is built. The exit
code is 1 when neither is `found`.

## `operation.cancel`

Request cancellation of a running operation. Running it from the command line
is **not yet available**: it reports that this build has no executor.

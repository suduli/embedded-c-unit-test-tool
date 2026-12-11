# Design: `build-run` (issue #432)

Approved by the owner on 2026-12-11.

## Why

Nothing takes a user's code through build and run: `generate-harness` output
compiles but has no tests, no `main` and no `--ectt-select`.

## Command

```
ectt build-run --root . --unit src/calc.c --harness ../gen/calc --output ../build
               [--sources JSON] [--cflags JSON] [--timeout 30]
```

- Tests are `void ectt_test_<name>(void)` functions in the harness's
  `test-cases` user region; a failed check is reported with `ectt_fail`.
- The command writes `ectt_main.c` into the output directory. It lists the tests
  (found in the preprocessed harness) and handles `--ectt-select <name>`. The
  harness generator does not change.
- `ectt.bld` runs the host GCC (argument lists, no shell).
- `ectt.exh.run_isolated` runs one process per test.
- The result set is printed and written to `results.json` in the output
  directory. Exit 0 all passed, 10 a test failed, errored or timed out, 1 build
  failure, no tests or incomplete.
- `run_isolated` change: a test process that reports no `RESULT` is an `error`
  result, even when it printed `FAILURE` lines first.

## Approaches

- **Chosen: tests written in C.** Works with the harness as generated today.
- Tests authored as `.tests` data files: the project's intended format, but no
  converter to C exists. Next package.
- Put `main` and test selection into the generator: existing harnesses would then
  refuse to regenerate.

## Not in this change

The authored link plan (`TOOL-ING-200`: its inputs need a recorded sha256, which
does not fit files rebuilt on every edit), `.tests` files, coverage, cross
builds, incremental rebuild.

# B1 end-to-end findings (sample project)

Scope: the sample under `tests/e2e/sample/` (unit.c, dep.c, driver.c) driven
through analysis, gcc:14 coverage capture, coverage measurement, merge of two
runs, and the HTML report. Driver: `tests/e2e/run_chain.py`. Tests:
`tests/e2e/test_chain.py`. No product code was changed. Each finding below is
a step that did not work as documented, or needed a workaround, with the
exact command and error.

## What worked

- Analysis model from libclang 18.1.1 for the three sources (`analysis.json`,
  deterministic: the test re-runs the chain and compares bytes).
- Docker gcc:14 compile with `--coverage -fcondition-coverage`, run, and
  `gcov --conditions -b --json-format` (GCC 14.4.0).
- `coverage-run` measurement for `unit.c` for run A, run B, and the merged
  document. Covered: run A 5, run B 5, merged 7.
- `merge_run_coverage` of the two runs, and the HTML reports.

## Findings

### F1 - `ectt coverage-run` has no executor through the CLI entry point

Command:

    .venv/Scripts/python.exe -m ectt.cli coverage-run --config gcc --source unit.c --analysis analysis.json --gcov unit.gcov.json --version-text "gcc (GCC) 14.4.0" --html out.html

Error (exit 1):

    ectt: error: operation is published in the catalogue but has no executor in this build: coverage-run [reason=operation_not_available]

Workaround used: call `ectt.cli.coverage_run.run_coverage_commands(argv)`
from Python. Not fixed here (product code).

### F2 - `--source` must name a file relative to the current directory

Command: the same as F1 run from the repository root.

Error (exit 1):

    ectt: error: --source does not name an existing file: unit.c

Workaround: run from `tests/e2e/sample/` (the driver changes directory for the
measurement step).

### F3 - Analysis depends on the working directory

Running `frontend.parse(SAMPLE/name, working_directory=SAMPLE)` with the
repository root as the working directory gave an analysis model of 1,268
bytes. From inside the sample folder with relative names it gave 6,888 bytes.
The small model was not inspected further; the driver now parses from the
sample folder. Cause unknown.

### F4 - Harness for a header-less unit includes a header that does not exist

`HarnessGenerator(model, uut_path="unit.c").generate()` produces
`#include "unit.h"` (`uut_header = unit.h`). The sample has no `unit.h`, and
the harness also includes `<stdio.h>` in its result protocol. The harness is
not compilable as generated for this sample. Not fixed; see
SECOND_PASS_B.md.

### F5 - Generated harness has no entry point and no case runner from the model alone

The generated source has `ectt:user-region` blocks for `test-cases` and
`user-helpers` but no `main`. Test cases come from authored input. The CLI
catalogue (`ectt --list-commands`) has no operation that builds and runs a
harness from a model: `cbt-*`, `host-run`, `coverage-run`, and
`operation.cancel` only. The chain stops here through the public surface.

### F6 - Recorded compile line is a plan, not what ran

`coverage-run` records in its output:

    gcc -g --coverage --coverage --coverage -fcondition-coverage -c -O0 -o build/obj/unit.o unit.c

The capture was `gcc --coverage -fcondition-coverage -O0 -DRUN_A -c unit.c dep.c driver.c`
(no `-g`, one `--coverage`). The `--coverage` flag appears three times in the
plan. The record is not the command that produced the gcov data.

### F7 - Stub generation not run

`clamp_step` (in `dep.c`) is called from `scale`. The stub generator
(`ectt.gen.stubs.generate_stubs`) was not exercised in B1, so the harness
path was not run end to end. Status: NOT ATTEMPTED.

### F8 - Harness compile and host run not run

Compiling the harness with the unit and stubs under Docker, and running it
through `ectt.exh`, was not done: F4 and F5 block it. Status: NOT ATTEMPTED.

### F9 - Interpreter-exit noise

Every run prints `Exception ignored in: Index.__del__ ... 'NoneType' object has
no attribute 'lib'` at exit (libclang `cindex`). Cosmetic; exit code 0.

## Docker notes (operational, not product)

- Use `MSYS_NO_PATHCONV=1` and a `C:/...` mount path; `cygpath -m` gives it.
- `gcov` writes `*.gcov.json.gz`; decompress with `zcat` before reading.

# coverage-run full run, GCC 14.4.0

Captured 2026-11-29 in the local `gcc:14` image (`--pull never --network none`).
The source is `tests/cov/fixtures/gcc14/mcdc.c`, copied to `src/app/mcdc.c`.
The compile line is `coverage-run`'s own planned command, run unchanged; its
object directory has to exist first.

    mkdir -p build/obj
    gcc -g --coverage --coverage --coverage -fcondition-coverage -c -O0 -o build/obj/mcdc.o src/app/mcdc.c
    gcc --coverage build/obj/mcdc.o -o app && ./app
    gcov --conditions -b --json-format build/obj/mcdc.o

`mcdc.gcov.json` is the decompressed output, re-indented with sorted keys.
gcov printed for the run: lines 94.12% of 17, branches executed 73.33% of 30,
taken at least once 46.67% of 30, condition outcomes covered 40.00% of 30.

Observed in the same session, not committed:

- compiling `/w/src/app/mcdc.c` records an absolute `file` name with
  `current_working_directory` `/w`; the unit path maps to it;
- the condition-limit probe, run again on this compiler, gave 64 (65 refused),
  as recorded in `tests/tch/fixtures/`;
- the plan repeats `--coverage` once per requested kind (harmless), and plans
  no link step: the link needs `--coverage` too.

# Two files with a shared header, and -O2 runs (GCC 14.4.0)

Captured 2026-11-29 in the local `gcc:14` image (`--pull never --network none`).
`shared.h` holds a `static inline` function used by `main.c` and `twice.c`.

    for n in main twice; do gcc --coverage -fcondition-coverage -O0 -c $n.c -o $n.o; done
    gcc --coverage main.o twice.o -o app && ./app
    for n in main twice; do gcov --conditions -b --json-format $n.o; done

`O2/` holds the same commands with `-O2`, and `shapes.c` (from `../gcc14/`)
captured at `-O2` the way it was at `-O0` (no `-b`). `mcdc.c` at `-O2` is
`../gcc14-corpus/O2/mcdc.gcov.json`. The `.gcov.json` files are the
decompressed output, re-indented with sorted keys.

## What -O2 changes

| program | statements -O0 | -O2 | functions -O0 | -O2 |
|---|---|---|---|---|
| two files | 13 of 18 | 9 of 10 | 3 of 4 | 2 of 2 |
| `mcdc.c` | 16 of 17 | 1 of 1 | 8 of 9 | 1 of 1 |
| `shapes.c` | 19 of 20 | 1 of 19 | 16 of 16 | 1 of 16 |

An uncalled `static` function disappears from the totals, so an optimised build
can read higher than the source warrants (`mcdc.c` reads 100 %). Coverage
figures should come from `-O0` builds, which is what the tool's build plan
uses.

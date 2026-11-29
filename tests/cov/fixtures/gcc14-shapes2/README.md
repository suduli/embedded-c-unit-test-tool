# Real GCC 14.4.0 direction checks on more C shapes

Captured 2026-11-29 with the local `gcc:14` image, no network, fresh temp
directory holding a copy only:

    gcc --coverage -fcondition-coverage -O0 -c shapes2.c -o shapes2.o
    gcc --coverage shapes2.o -o shapes2 && ./shapes2
    gcov --conditions -b --json-format shapes2.o

Every function is called exactly once with known values; the loop condition
of `double_negate_loop` evaluates three times (T, T, then F by
short-circuit). The decompressed `.gcov.json` is committed re-indented with
sorted keys.

Observations (record shapes, not defects):

- A `switch` produces NO condition record; the `if` inside a case does.
- A ternary nested inside a condition (`(a ? b : c) && a`) is FLATTENED by
  GCC into ONE record together with the enclosing decision's conditions
  (here 3 conditions on line 14). ectt.ana extracts two decisions, so
  nothing matches: the record reads with unknown directions and the two
  source decisions are `no_condition_record` — honest, never a guessed
  direction.
- Negation around macros (`WRAP(a)` -> `(!(a))`, `!BOTH(a, b)`) and `!`
  over a comparison are tracked with the leaf under the `!` inverted,
  exactly like direct negation; ectt.cov's polarity restore reads the
  leaf's direction correctly.
- `!!` in a loop condition is even negation: tracked as the leaf, no swap.
- `_Bool` and pointer conditions are tracked like ordinary conditions.

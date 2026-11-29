# Real GCC 14.4.0 condition records at -O2 (polarity fixtures)

Captured 2026-11-29 with the local `gcc:14` image, no network, fresh temp
directories holding copies only. The corpus -O2 captures live in
`fixtures/gcc14-corpus/{O2,O2-noipa}/` (see corpus/README.md); this
directory adds the polarity fixtures and a volatile-argument variant:

    # plain -O2 (polarity1.c, polarity2.c from fixtures/gcc14/)
    gcc --coverage -fcondition-coverage -O2 -c NAME.c -o NAME.o
    gcc --coverage NAME.o -o NAME && ./NAME
    gcov --conditions -b --json-format NAME.o

    # -O2 -fno-inline: identical output to plain -O2 (pinned by test)

    # polarity-var.c: the polarity shapes with VOLATILE arguments (GCC
    # cannot constant-propagate them), captured at -O0 and -O2:
    gcc --coverage -fcondition-coverage -O0 -c polarity-var.c -o p0.o && ...
    gcc --coverage -fcondition-coverage -O2 -c polarity-var.c -o p2.o && ...

Findings (all pinned in `tests/cov/test_gcc14_o2_polarity.py`):

- **Value decisions vanish.** The top-of-value `&&` / `||` records
  (`return !(a && b)`, `return a && !b`) do not exist at -O2 at all —
  with constant arguments AND with volatile arguments.
- **Surviving records merge and stay on their line.** Every multi-condition
  decision becomes a 1-2 condition record on the SAME source line. No line
  move was observed anywhere.
- **The merged records show nothing** for these single-call programs:
  every outcome of every merged condition is not-covered at -O2, with
  constant arguments AND with volatile ones (so it is not call-site
  specialisation), and `-fno-inline` changes nothing (so it is not
  inlining either).
- Through `measure_mcdc` no source decision ever gets a claimed direction
  at -O2: the 1-condition source decisions still match a record but it
  shows nothing (both directions read False = "not shown"); the merged
  records match no source decision (unknown directions, the source
  decisions are `no_condition_record`); the vanished decisions are
  `no_condition_record`. The result is `measured` with `complete=False`
  and `covered=0`.

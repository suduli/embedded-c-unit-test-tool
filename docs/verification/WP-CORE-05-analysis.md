# WP-CORE-05 — Analysis: performance, scale and memory envelope

2026-12-11. The package **cannot exit yet**: TOOL-NFR-030, 040 and 150 are provisional and are to
be calibrated after the pilot (decision D-04). This note records measurements only; no threshold
in SRS-001 is changed.

## Acceptance criteria

PLAN-001 §5.4 records none. Drafted from the requirement texts:

| AC | Statement | State |
|---|---|---|
| AC-1 | A repeatable measurement exists for environment creation, scale and peak memory | met: `tools/bench/nfr_envelope.py` |
| AC-2 | TOOL-NFR-050: 500 translation units and 10,000 test cases are handled | shown for analysis and test-case storage; no 500-unit build or run |
| AC-3 | TOOL-NFR-030 / 040 / 150 meet calibrated limits | open (calibration deferred) |

## Measurement

`python tools/bench/nfr_envelope.py`, 2026-12-24, Windows, 16 logical processors, Python 3.11.13,
GCC 14.2, generated sources of 1000 lines per unit (100 small functions).

| Quantity | Result | Requirement text |
|---|---|---|
| One unit: parse, analysis model, harness | 0.34 s | NFR-030: under 30 s (provisional) |
| Second `build-run` of an unchanged suite of 100 tests | 2.6 s | NFR-040: under 10 s (provisional) |
| 500 units: parse and analysis model, one process | 137 s | NFR-050: shall scale to this |
| 10,000 test cases: write / read back | 2.0 s / 1.6 s | NFR-050 |
| Peak resident memory of the whole run, one process | 713 MiB | NFR-150: documented ceiling (not yet set) |

`ECTT_PERF=1 pytest tests/core/test_perf_smoke.py` checks the NFR-030 and 040 limits.

## Limits

- The sources are synthetic, with no includes. Real units with large headers will be slower.
- "Environment creation" here stops at generated harness text: nothing is compiled or linked.
- The 100 tests of the NFR-040 run are hand-written and trivial. The time is dominated by the
  compile and by one process per test; a large unit or slow tests will take longer.
- The memory figure is for one process. Parallel parsing (#499) adds its workers, which were not
  measured.
- TOOL-NFR-150 also asks for predictable degradation near the memory limit. Nothing implements
  that.
- One run on one machine; "typical developer hardware" is not defined.

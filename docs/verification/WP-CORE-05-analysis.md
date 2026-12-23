# WP-CORE-05 — Analysis: performance, scale and memory envelope

2026-12-24. The package **cannot exit yet**. The commit after the measurement proposes calibrated
limits in SRS-001 for TOOL-NFR-030 (30 s, unchanged), 040 (10 s, unchanged) and 150 (2 GiB); they
stand only if the owner accepts them (decision D-04 deferred calibration to after the pilot).

## Acceptance criteria

PLAN-001 §5.4 records none. Drafted from the requirement texts:

| AC | Statement | State |
|---|---|---|
| AC-1 | A repeatable measurement exists for environment creation, scale and peak memory | met: `tools/bench/nfr_envelope.py` |
| AC-2 | TOOL-NFR-050: 500 translation units and 10,000 test cases are handled | shown for analysis and test-case storage; no 500-unit build or run |
| AC-3 | TOOL-NFR-030 / 040 / 150 meet calibrated limits | proposed, awaiting the owner; NFR-150 memory is not summed over workers yet |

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
  measured. A process analysing one such unit peaks at 47 MiB, so eight workers would add
  roughly 400 MiB: an estimate, not a measurement.
- TOOL-NFR-150 also asks for predictable degradation near the memory limit. Nothing implements
  that.
- One run on one machine; "typical developer hardware" is not defined.

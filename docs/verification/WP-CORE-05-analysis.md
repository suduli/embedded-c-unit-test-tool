# WP-CORE-05 — Analysis: performance, scale and memory envelope

2026-12-11. The package **cannot exit yet**: TOOL-NFR-030, 040 and 150 are provisional and are to
be calibrated after the pilot (decision D-04). This note records measurements only; no threshold
in SRS-001 is changed.

## Acceptance criteria

PLAN-001 §5.4 records none. Drafted from the requirement texts:

| AC | Statement | State |
|---|---|---|
| AC-1 | A repeatable measurement exists for environment creation, scale and peak memory | met: `tools/bench/nfr_envelope.py` |
| AC-2 | TOOL-NFR-050: 500 translation units and 10,000 test cases are handled | shown for analysis and test-case storage only |
| AC-3 | TOOL-NFR-030 / 040 / 150 meet calibrated limits | open (calibration deferred) |

## Measurement

`python tools/bench/nfr_envelope.py`, Windows, 16 logical processors, Python 3.11.13, generated
sources of 1000 lines per unit (100 small functions).

| Quantity | Result | Requirement text |
|---|---|---|
| One unit: parse, analysis model, harness | 0.32 s | NFR-030: under 30 s (provisional) |
| 500 units: parse and analysis model | 175 s | NFR-050: shall scale to this |
| 10,000 test cases: write / read back | 1.8 s / 7.4 s | NFR-050 |
| Peak resident memory of the whole run | 690 MiB | NFR-150: documented ceiling (not yet set) |

## Limits

- The sources are synthetic, with no includes. Real units with large headers will be slower.
- "Environment creation" here stops at generated harness text: nothing is compiled or linked.
- TOOL-NFR-040 is **not measured**: re-running a compiled suite needs a build port that the tool
  does not ship.
- TOOL-NFR-150 also asks for predictable degradation near the memory limit. Nothing implements
  that.
- One run on one machine; "typical developer hardware" is not defined.

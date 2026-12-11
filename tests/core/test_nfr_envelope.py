# implements: TOOL-NFR-050
"""The envelope measurement runs end to end (at a small size).

The full size is a demonstration run by hand; see the WP-CORE-05 note.
"""

from __future__ import annotations

from bench import nfr_envelope


def test_measurement_runs_at_a_small_size() -> None:
    result = nfr_envelope.measure(units=3, cases=30, lines=50)
    assert result["size"] == {"units": 3, "test_cases": 30, "lines_per_unit": 50}
    assert result["peak_memory_mib"] > 1
    assert all(value >= 0 for value in result["scale"].values())

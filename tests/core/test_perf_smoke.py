# implements: TOOL-NFR-030, TOOL-NFR-040
"""The provisional time limits of SRS-001, measured at small scale.

Skipped unless ``ECTT_PERF=1``: wall-clock limits would fail on a loaded runner.
"""

from __future__ import annotations

import os
import shutil

import pytest
from bench import nfr_envelope

pytestmark = pytest.mark.skipif(
    os.environ.get("ECTT_PERF") != "1" or shutil.which("gcc") is None,
    reason="needs ECTT_PERF=1 and gcc on PATH",
)


def test_environment_and_rerun_are_within_the_provisional_limits() -> None:
    found = nfr_envelope.measure(units=1, cases=1, lines=1000, suite=100)
    assert found["environment_one_unit_seconds"] < 30
    assert found["rerun_suite"]["seconds"] < 10

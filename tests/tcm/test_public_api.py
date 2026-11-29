"""The test-case package's declared public surface is importable from it.

``ectt.tcm.__all__`` is a promise: ``from ectt.tcm import <name>`` resolves
for every name in it. The range-checking and interchange errors were declared
without the import that binds them (found 2026-11-27 by a cross-package
surface check, recorded in the 11-23 SECOND_PASS_B), and nothing failed,
because tests imported them from ``ectt.tcm.errors`` directly. This guard
pins the promise: nothing is declared that is not bound, and nothing is
declared twice. What the submodules publish beyond the package surface is an
owner API decision and deliberately not asserted here.
"""

from __future__ import annotations

import ectt.tcm


def test_every_declared_export_is_bound_on_the_package() -> None:
    """verifies: ``from ectt.tcm import <name>`` resolves for every name in ``__all__``."""
    missing = [name for name in ectt.tcm.__all__ if not hasattr(ectt.tcm, name)]
    assert missing == []


def test_no_export_is_declared_twice() -> None:
    declared = list(ectt.tcm.__all__)
    assert len(declared) == len(set(declared))


def test_the_range_and_interchange_errors_are_importable_from_the_package() -> None:
    """verifies: TOOL-TCD-010 — the documented error hierarchy is public."""
    from ectt.tcm import (
        InterchangeError,
        RangeCheckingError,
        RangeExpansionError,
        errors,
    )

    assert InterchangeError is errors.InterchangeError
    assert RangeCheckingError is errors.RangeCheckingError
    assert RangeExpansionError is errors.RangeExpansionError

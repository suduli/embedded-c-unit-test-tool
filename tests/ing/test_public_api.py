"""The ingestion package's declared public surface is importable from it.

``ectt.ing.__all__`` is a promise: ``from ectt.ing import <name>`` resolves
for every name in it. The multi-toolchain ingestion names (WP-ING-06) were
declared without the import that binds them (found 2026-11-27 by a
cross-package surface check, recorded in the 11-23 SECOND_PASS_B), and
nothing failed, because tests imported them from ``ectt.ing.multitool``
directly. This guard pins the promise: nothing is declared that is not
bound, and nothing is declared twice. What the submodules publish beyond the
package surface is an owner API decision and deliberately not asserted here.
"""

from __future__ import annotations

import ectt.ing


def test_every_declared_export_is_bound_on_the_package() -> None:
    """verifies: ``from ectt.ing import <name>`` resolves for every name in ``__all__``."""
    missing = [name for name in ectt.ing.__all__ if not hasattr(ectt.ing, name)]
    assert missing == []


def test_no_export_is_declared_twice() -> None:
    declared = list(ectt.ing.__all__)
    assert len(declared) == len(set(declared))


def test_the_multi_toolchain_surface_is_importable_from_the_package() -> None:
    """verifies: TOOL-ING-010 — the WP-ING-06 names resolve from the package."""
    from ectt.ing import (
        MultiToolchainIngestion,
        ToolchainEntry,
        UnknownToolchainError,
        ingest_multi_toolchain,
        multitool,
    )

    assert MultiToolchainIngestion is multitool.MultiToolchainIngestion
    assert ToolchainEntry is multitool.ToolchainEntry
    assert UnknownToolchainError is multitool.UnknownToolchainError
    assert ingest_multi_toolchain is multitool.ingest_multi_toolchain

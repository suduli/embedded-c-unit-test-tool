"""The analysis package's declared public surface is importable from it.

``ectt.ana.__all__`` is a promise: ``from ectt.ana import <name>`` resolves
for every name in it. ``SchemaVersionError`` was added to that list without
the import that binds it (found 2026-11-27 by a cross-package surface check,
recorded in the 11-23 SECOND_PASS_B), and nothing failed, because tests
imported it from ``ectt.ana.errors`` directly. This guard pins the promise:
nothing is declared that is not bound, and nothing is declared twice. What
the submodules publish beyond the package surface is an owner API decision
and deliberately not asserted here.
"""

from __future__ import annotations

import ectt.ana


def test_every_declared_export_is_bound_on_the_package() -> None:
    """verifies: ``from ectt.ana import <name>`` resolves for every name in ``__all__``."""
    missing = [name for name in ectt.ana.__all__ if not hasattr(ectt.ana, name)]
    assert missing == []


def test_no_export_is_declared_twice() -> None:
    declared = list(ectt.ana.__all__)
    assert len(declared) == len(set(declared))


def test_the_schema_version_error_is_importable_from_the_package() -> None:
    """verifies: TOOL-PAR-110 — the documented schema-gate error is public."""
    from ectt.ana import SchemaVersionError, errors

    assert SchemaVersionError is errors.SchemaVersionError

"""Atomic replace while something else briefly holds the file (Windows)."""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

import pytest

from ectt.tcm import datacases

OLD = b"old\n"


@pytest.mark.skipif(sys.platform != "win32", reason="POSIX lets a held file be replaced")
def test_a_save_succeeds_once_the_other_handle_lets_go(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """verifies: TOOL-NFR-080, DSN-CORE-060"""
    target = tmp_path / "calc.tests"
    target.write_bytes(OLD)
    with target.open("rb") as held:
        # Released from inside the wait, so there is no thread or timing in the test.
        monkeypatch.setattr(time, "sleep", lambda _seconds: held.close())
        datacases.save_test_cases_file(datacases.TestCasesFile(1, ()), target)
    assert target.read_bytes() != OLD
    assert list(tmp_path.iterdir()) == [target]


@pytest.mark.parametrize("winerror, attempts", [(5, 7), (32, 7), (None, 1)])
def test_a_save_that_cannot_replace_gives_up_and_keeps_the_old_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, winerror: int | None, attempts: int
) -> None:
    """verifies: TOOL-NFR-080, DSN-CORE-060"""
    target = tmp_path / "calc.tests"
    target.write_bytes(OLD)
    error = PermissionError("held")
    if winerror is not None:
        error.winerror = winerror  # type: ignore[attr-defined]  # settable on every platform
    calls: list[object] = []

    def refuse(source: object, destination: object) -> None:
        calls.append(source)
        raise error

    monkeypatch.setattr(os, "replace", refuse)
    monkeypatch.setattr(time, "sleep", lambda _seconds: None)
    with pytest.raises(PermissionError) as raised:
        datacases.save_test_cases_file(datacases.TestCasesFile(1, ()), target)
    assert raised.value is error
    assert len(calls) == attempts
    assert target.read_bytes() == OLD
    assert list(tmp_path.iterdir()) == [target]

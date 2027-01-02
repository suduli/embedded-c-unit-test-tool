# implements: TOOL-UIX-370
"""The ``ectt_progress`` lines carry their format version, and the window reads them."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from ectt.cli import build_run
from ectt.gui.results import RunProgress
from ectt.rep.tree import PROGRESS_VERSION


def test_every_progress_line_says_its_version(capsys: pytest.CaptureFixture[str]) -> None:
    build_run._progress("build")
    build_run._test_progress("done", 1, 1, "suite.case", "pass")
    lines = capsys.readouterr().err.splitlines()
    assert [json.loads(line)["ectt_progress"]["v"] for line in lines] == [PROGRESS_VERSION] * 2
    progress = RunProgress([1])
    assert all(progress.feed(line) for line in lines) and progress.done == 1


def test_a_version_the_window_does_not_know_is_not_read_as_progress() -> None:
    line = json.dumps({"ectt_progress": {"event": "build", "v": PROGRESS_VERSION + 1}})
    assert not RunProgress([1]).feed(line)


def test_the_version_is_documented() -> None:
    text = (Path(__file__).parents[2] / "docs" / "user" / "commands.md").read_text(encoding="utf-8")
    assert f'"v": {PROGRESS_VERSION}' in text

# implements: TOOL-INS-110
"""``version`` reports the tool, build and principal dependency versions."""

from __future__ import annotations

import importlib.metadata
import io
import json

import pytest

from ectt.cli.dispatch import run


def test_it_reports_the_tool_and_its_runtime_dependencies(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ECTT_BUILD_ID", "build-7")
    out, err = io.StringIO(), io.StringIO()
    assert run(["version"], stdout=out, stderr=err) == 0, err.getvalue()
    report = json.loads(out.getvalue())
    assert report["tool"] == "ectt"
    assert report["tool_version"] == importlib.metadata.version("ectt")
    assert report["build_id"] == "build-7"
    assert report["dependencies"] == {
        name: importlib.metadata.version(name) for name in ("PyYAML", "libclang")
    }

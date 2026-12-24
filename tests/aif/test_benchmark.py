"""The AI benchmark scores any provider on the fixtures (IMP-E6.S4, #507).

Verifies: TOOL-AIF-210.

The scripted replies below check the scoring; they say nothing about any model.
"""

from __future__ import annotations

import pathlib
import shutil
import sys

import pytest

from ectt.aif import fake_provider

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import ai_benchmark  # noqa: E402

needs_gcc = pytest.mark.skipif(shutil.which("gcc") is None, reason="gcc is not installed")


def _scripted(*values: str):
    """A provider that proposes the same ``v`` values for every function."""

    def respond(request):
        function = request["prompt"].split("cases for ")[1].split(" ")[0]
        cases = "".join(
            f'  - id: "p{i}"\n    unit: "{function}.c"\n    function: "{function}"\n'
            f'    inputs:\n      parameters:\n        v: "{value}"\n'
            "    expected: {}\n    stubs: {}\n"
            for i, value in enumerate(values)
        )
        return {
            "interface_version": "1.0",
            "request_id": request["request_id"],
            "model_id": "scripted",
            "model_version": "1",
            "result": {"kind": "artifact", "text": f'schema_version: "1"\ntest_cases:\n{cases}'},
        }

    return fake_provider(respond)


def test_the_fixture_set_has_between_ten_and_twenty_functions() -> None:
    """verifies: TOOL-AIF-210"""
    fixtures = ai_benchmark.load_fixtures()
    assert 10 <= len(fixtures) <= 20


@needs_gcc
def test_every_fixture_has_a_coverage_gap() -> None:
    """verifies: TOOL-AIF-210"""
    result = ai_benchmark.run(fake_provider())
    assert all(row["uncovered_lines"] > 0 for row in result["functions"])
    # The default fake replies with a hash, never a test case.
    assert result["rejection_rate"] == 1.0
    assert result["coverage_gain"] == 0.0
    assert result["build_rate"] is None


@needs_gcc
def test_scores_follow_what_the_provider_proposed(tmp_path) -> None:
    """verifies: TOOL-AIF-210"""
    result = ai_benchmark.run(_scripted("-1", "0", "x; system(0)"), only=["sign"])
    (row,) = result["functions"]
    assert result["models"] == ["scripted@1"]
    # -1 and 0 each reach a new line; the text that is not an integer is never compiled.
    assert (row["accepted"], row["rejected"]) == (2, 1)
    assert result["build_rate"] == pytest.approx(2 / 3)
    assert result["rejection_rate"] == pytest.approx(1 / 3)
    assert result["coverage_gain"] == 1.0


@needs_gcc
def test_a_provider_that_always_fails_is_scored_as_rejected() -> None:
    """verifies: TOOL-AIF-210"""

    def down(request):
        raise RuntimeError("down")

    result = ai_benchmark.run(fake_provider(down), only=["sign"])
    (row,) = result["functions"]
    assert (row["failed_calls"], row["rejected"], row["proposed"]) == (1, 1, 0)
    assert result["rejection_rate"] == 1.0 and result["build_rate"] is None


def test_without_a_compiler_nothing_is_scored(monkeypatch) -> None:
    """verifies: TOOL-AIF-210"""
    monkeypatch.setattr(ai_benchmark.shutil, "which", lambda name: None)
    result = ai_benchmark.run(fake_provider())
    assert result["status"] == "not measured"
    assert result["build_rate"] is result["coverage_gain"] is result["rejection_rate"] is None

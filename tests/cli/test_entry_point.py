# implements: TOOL-CIC-010
"""The shipped entry point runs the operations it publishes.

``run()`` is what ``python -m ectt.cli`` calls. Each module runner is tested on
its own elsewhere; these tests make sure the entry point actually reaches them.
"""

from __future__ import annotations

import io
import json
import subprocess
import sys
from pathlib import Path

import pytest

from ectt.api.catalogue import default_catalogue
from ectt.cli.dispatch import run

ANALYSIS = Path(__file__).parents[1] / "e2e" / "expected" / "analysis.json"


def _run(argv: list[str]) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    code = run(argv, stdout=out, stderr=err)
    return code, out.getvalue(), err.getvalue()


# ``version``, ``compiler-check`` and ``environment-check`` take no input, so neither can be made to fail by one;
# test_version_command and tests/tch/test_detect.py run them. ``project-create`` makes whatever directory it is
# given, so it cannot fail on a made-up one; tests/cli/test_environment_commands.py runs it.
@pytest.mark.parametrize("name", [n for n in default_catalogue().names() if n not in ("operation.cancel", "version", "compiler-check", "environment-check", "project-create")])
def test_every_published_command_has_an_executor(name: str) -> None:
    """Given well-formed but useless values, a command fails on them, not as unwired."""
    argv = [name]
    for argument in default_catalogue().get(name).arguments:
        if argument.required:
            argv += [argument.name, "no-such-input"]
    code, _, err = _run(argv)
    assert code != 0
    assert "operation_not_available" not in err
    assert err.startswith("ectt: error:")


def test_generate_harness_runs_from_the_entry_point(tmp_path: Path) -> None:
    code, out, err = _run(
        ["generate-harness", "--analysis", str(ANALYSIS), "--unit", "unit.c", "--output", str(tmp_path / "out")]
    )
    assert code == 0, err
    assert json.loads(out)["unit"] == "unit.c"


def test_the_python_dash_m_process_runs_a_command() -> None:
    coverage = json.dumps({"t1": ["a"], "t2": ["a"]})
    result = subprocess.run(
        [sys.executable, "-m", "ectt.cli", "cbt-minimize-suite", "--coverage", coverage],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)


def test_a_missing_argument_is_a_usage_error() -> None:
    with pytest.raises(SystemExit) as exc_info:
        _run(["generate-harness"])
    assert exc_info.value.code == 2


def test_cancel_still_reports_that_it_has_no_executor() -> None:
    code, _, err = _run(["operation.cancel", "--target-id", "1"])
    assert code == 1
    assert "operation_not_available" in err

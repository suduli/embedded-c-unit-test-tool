# implements: TOOL-NFR-130, TOOL-NFR-160
"""Command-level logging and the diagnostic bundle."""

from __future__ import annotations

import io
import json
from pathlib import Path

from ectt.cli import run


def _run(argv: list[str]) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    code = run(argv, stdout=out, stderr=err)
    return code, out.getvalue(), err.getvalue()


def test_a_default_run_prints_nothing_more() -> None:
    """verifies: TOOL-NFR-130 - the log is recorded, not printed, by default."""
    code, _, err = _run(["version"])
    assert code == 0 and err == ""


def test_verbose_prints_the_log_to_standard_error() -> None:
    """verifies: TOOL-NFR-130 - verbosity is configurable and visible."""
    _, _, err = _run(["--verbosity", "verbose", "version"])
    assert "ectt: log: command started: version" in err
    assert "ectt: log: command finished: exit status 0" in err
    assert "option " not in err  # values are for debug only


def test_debug_adds_option_values() -> None:
    """verifies: TOOL-NFR-130 - debug is the most detailed level."""
    _, _, err = _run(["--verbosity", "debug", "cbt-minimize-suite", "--coverage", "{}", "--target-id", "abc"])
    assert "option --target-id = abc" in err
    assert "option --coverage = <inline JSON, 2 characters>" in err


def test_the_bundle_is_written_on_request(tmp_path: Path) -> None:
    """verifies: TOOL-NFR-160 - version, configuration, log, command, exit status, manifest."""
    target = tmp_path / "out" / "bundle.json"
    code, _, _ = _run(["--diagnostic-bundle", str(target), "version"])
    bundle = json.loads(target.read_text(encoding="utf-8"))
    assert code == 0 and bundle["exit_status"] == 0
    assert bundle["command"] == "ectt version"
    assert bundle["ectt_version"]
    assert "command started: version" in bundle["log_excerpt"]
    assert "command finished: exit status 0" in bundle["log_excerpt"]
    assert bundle["manifest_entries"]


def test_a_failing_command_still_writes_the_bundle(tmp_path: Path) -> None:
    """verifies: TOOL-NFR-160 - the bundle is there when it matters: after a failure."""
    target = tmp_path / "bundle.json"
    code, _, err = _run(
        [
            "--diagnostic-bundle",
            str(target),
            "generate-harness",
            "--analysis",
            str(tmp_path / "missing.json"),
            "--unit",
            "u.c",
            "--output",
            str(tmp_path / "gen"),
        ]
    )
    bundle = json.loads(target.read_text(encoding="utf-8"))
    assert code != 0 and bundle["exit_status"] == code
    assert any(line.startswith("command failed:") for line in bundle["log_excerpt"])
    assert dict(map(tuple, bundle["configuration"]))["--unit"] == "u.c"
    assert err.startswith("ectt: error:")


def test_quiet_records_nothing() -> None:
    """verifies: TOOL-NFR-130 - quiet keeps the log empty."""
    _, _, err = _run(["--verbosity", "quiet", "version"])
    assert err == ""


SECRET = 'int secret_computation(int proprietary_value) { return proprietary_value * 7919; }'
ANALYSIS = Path(__file__).parents[1] / "e2e" / "expected" / "analysis.json"


def test_inline_json_values_are_recorded_by_size_only(tmp_path: Path) -> None:
    """verifies: TOOL-SEC-120 - text from the user's source never reaches the bundle through an option."""
    target = tmp_path / "bundle.json"
    stubs = '[{"name": "' + SECRET + '"'
    code, _, _ = _run(
        [
            "--verbosity",
            "debug",
            "--diagnostic-bundle",
            str(target),
            "generate-harness",
            "--analysis",
            str(ANALYSIS),
            "--unit",
            "unit.c",
            "--output",
            str(tmp_path / "gen"),
            "--stubs",
            stubs,
        ]
    )
    text = target.read_text(encoding="utf-8")
    assert code != 0 and "proprietary_value" not in text
    assert "<inline JSON, " in text


def test_a_malformed_tests_file_is_not_quoted_in_the_bundle(tmp_path: Path) -> None:
    """verifies: TOOL-SEC-120 - an error about a project file names the path and line, not its text."""
    bad = tmp_path / "bad.tests"
    bad.write_text("name: x\n" + SECRET + "\n  : : bad\n", encoding="utf-8")
    target = tmp_path / "bundle.json"
    code, _, err = _run(
        [
            "--diagnostic-bundle",
            str(target),
            "generate-harness",
            "--analysis",
            str(ANALYSIS),
            "--unit",
            "unit.c",
            "--output",
            str(tmp_path / "gen"),
            "--test-cases",
            str(bad),
        ]
    )
    assert code != 0 and "proprietary_value" not in err
    assert "proprietary_value" not in target.read_text(encoding="utf-8")


def test_a_bundle_that_cannot_be_written_is_not_a_success(tmp_path: Path) -> None:
    """verifies: TOOL-NFR-160 - a requested file that is not there is reported and fails."""
    blocker = tmp_path / "file"
    blocker.write_text("x", encoding="utf-8")
    code, _, err = _run(["--diagnostic-bundle", str(blocker / "bundle.json"), "version"])
    assert code == 1
    assert "cannot write the diagnostic bundle" in err


def test_an_unknown_verbosity_is_a_usage_error() -> None:
    """verifies: TOOL-NFR-130 - only the four levels are accepted."""
    try:
        _run(["--verbosity", "loud", "version"])
    except SystemExit as exc:
        assert exc.code == 2
    else:  # pragma: no cover
        raise AssertionError("argparse should refuse the level")

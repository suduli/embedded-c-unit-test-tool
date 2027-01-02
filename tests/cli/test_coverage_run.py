# implements: TOOL-COV-050, TOOL-COV-190
"""The coverage-run command: MC/DC flags applied on the run path, GCC 13 case, refusals.

Runs entirely on committed evidence (the gcc14 fixtures and the recorded
condition-limit probe) — no compiler, no Docker, no network.
"""

from __future__ import annotations

import io
import json
import shutil
from dataclasses import replace
from pathlib import Path

import pytest

from ectt.cli.coverage_run import run_coverage_commands
from ectt.core.determinism import FixedClock

GCC14 = Path(__file__).resolve().parents[1] / "cov" / "fixtures" / "gcc14"
PROBE = Path(__file__).resolve().parents[1] / "tch" / "fixtures" / "gcc-14.4.0-condition-limit.json"
GCC_14 = "gcc (GCC) 14.4.0"
GCC_13 = "gcc (GCC) 13.3.0"


def _analysis_model(source_root: Path, name: str, tmp_path: Path) -> Path:
    """A real 1.6 analysis model for the copied unit, written next to it."""
    from ectt.ana.frontend import parse
    from ectt.ana.interface import extract
    from ectt.ana.persist import assemble_analysis_model

    unit = extract(parse(source_root / f"{name}.c", args=["-std=gnu11"]), working_directory=source_root)
    model = assemble_analysis_model([replace(unit, path=f"{name}.c")], source_root=source_root, clock=FixedClock())
    path = tmp_path / "analysis.json"
    path.write_text(model.to_json(), encoding="utf-8")
    return path


@pytest.fixture()
def unit_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """One unit (mcdc.c) with its captured gcov output, as the process cwd."""
    shutil.copy(GCC14 / "mcdc.c", tmp_path / "mcdc.c")
    shutil.copy(GCC14 / "mcdc.gcov.json", tmp_path / "mcdc.gcov.json")
    monkeypatch.chdir(tmp_path)
    return tmp_path


def _run(argv: list[str], cwd_analysis: Path | None = None) -> tuple[int, dict, str]:
    out, err = io.StringIO(), io.StringIO()
    code = run_coverage_commands(argv, stdout=out, stderr=err)
    view = json.loads(out.getvalue()) if out.getvalue().strip() else {}
    return code, view, err.getvalue()


def _argv(unit_dir: Path, **extra: str) -> list[str]:
    argv = [
        "coverage-run",
        "--config",
        "gcc",
        "--source",
        "mcdc.c",
        "--gcov",
        extra.get("gcov", str(unit_dir / "mcdc.gcov.json")),
    ]
    if extra.get("analysis", "yes") == "yes":
        argv += ["--analysis", str(unit_dir / "analysis.json")]
    argv += ["--version-text", extra.get("version", GCC_14)]
    if extra.get("probe", "yes") == "yes":
        argv += ["--probe-evidence", str(PROBE)]
    return argv


def test_the_happy_path_plans_mc_dc_and_measures_from_the_fixture(unit_dir: Path) -> None:
    """verifies: TOOL-COV-050, TOOL-COV-190"""
    analysis = _analysis_model(unit_dir, "mcdc", unit_dir)
    assert analysis.is_file()
    code, view, err = _run(_argv(unit_dir))
    assert code == 0, err
    assert view["mcdc"]["available"] is True
    assert (view["mcdc"]["compiler_version"], view["mcdc"]["max_conditions"]) == ("14.4", 64)
    assert view["gcov_flags"] == ["--conditions"]
    flags = view["compile"][0]["command_line"].split()
    assert "-fcondition-coverage" in flags and "--coverage" in flags
    assert view["coverage_kinds_planned"] == ["line", "branch", "mcdc"]
    assert view["measurement"]["status"] == "measured"
    assert view["measurement"]["file"] == "mcdc.c"


def test_gcc_13_runs_the_other_coverage_and_carries_the_reason(unit_dir: Path) -> None:
    """verifies: TOOL-COV-190 — a GCC older than 14 is "not available" (owner answer)."""
    _analysis_model(unit_dir, "mcdc", unit_dir)
    code, view, err = _run(_argv(unit_dir, version=GCC_13))
    assert code == 0, err
    assert view["mcdc"]["available"] is False
    assert view["mcdc"]["reason"] == "mcdc_not_available"
    assert view["gcov_flags"] == []
    flags = view["compile"][0]["command_line"].split()
    assert "-fcondition-coverage" not in flags and "--coverage" in flags
    assert view["coverage_kinds_planned"] == ["line", "branch"]
    assert view["measurement"]["status"] == "unmeasured"
    assert view["measurement"]["reason"] == "mcdc_not_available"


def test_omitted_version_evidence_is_unknown_never_a_verdict(unit_dir: Path) -> None:
    """verifies: TOOL-COV-190"""
    code, view, err = _run(_argv(unit_dir, version="", analysis="no"))
    assert code == 0, err
    assert view["mcdc"]["reason"] == "mcdc_version_unknown"
    assert "-fcondition-coverage" not in view["compile"][0]["command_line"]


def test_an_unknown_configuration_is_a_usage_error(unit_dir: Path) -> None:
    code, _view, err = _run(["coverage-run", "--config", "ghost-cc", "--source", "mcdc.c"])
    assert code == 1
    assert "ghost-cc" in err


def test_a_missing_source_file_is_a_usage_error(unit_dir: Path) -> None:
    code, _, err = _run(["coverage-run", "--config", "gcc", "--source", "no-such.c"])
    assert code == 1
    assert "no-such.c" in err


def test_a_unit_missing_from_the_analysis_model_is_refused(unit_dir: Path) -> None:
    """The model describes shapes.c; the run asks for mcdc.c — no guessing."""
    _analysis_model(GCC14, "shapes", unit_dir)
    code, _, err = _run(_argv(unit_dir))
    assert code == 1
    assert "no unit 'mcdc.c'" in err


def test_an_ambiguous_gcov_name_refuses_the_run(unit_dir: Path, tmp_path: Path) -> None:
    """The same unit recorded twice cannot be told apart, so nothing is measured."""
    (tmp_path / "ambiguous.gcov.json").write_text(
        json.dumps(
            {
                "format_version": "2",
                "gcc_version": "14.4.0",
                "data_file": "run.gcda",
                "current_working_directory": "/w",
                "files": [
                    {"file": "mcdc.c", "lines": []},
                    {"file": "/w/mcdc.c", "lines": []},
                ],
            }
        ),
        encoding="utf-8",
    )
    code, _, err = _run(_argv(unit_dir, analysis="no", gcov=str(tmp_path / "ambiguous.gcov.json")))
    assert code == 1
    assert "ambiguous" in err


def test_the_output_is_deterministic(unit_dir: Path) -> None:
    """verifies: TOOL-COV-050"""
    _analysis_model(unit_dir, "mcdc", unit_dir)
    first = _run(_argv(unit_dir))
    second = _run(_argv(unit_dir))
    assert first[1] == second[1]


FULL_RUN = Path(__file__).resolve().parent / "fixtures" / "gcc14-coverage-run"


def test_the_full_run_capture_of_a_nested_unit_measures_what_gcc_reported(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """verifies: TOOL-COV-050 — evidence captured by executing this command's own
    compile plan in gcc:14 (see the fixture README). gcov's own summary of the
    same run was "Condition outcomes covered:40.00% of 30"."""
    unit = "src/app/mcdc.c"
    (tmp_path / "src" / "app").mkdir(parents=True)
    shutil.copy(GCC14 / "mcdc.c", tmp_path / unit)
    monkeypatch.chdir(tmp_path)
    argv = [
        "coverage-run", "--config", "gcc", "--source", unit,
        "--gcov", str(FULL_RUN / "mcdc.gcov.json"),
        "--version-text", GCC_14, "--probe-evidence", str(PROBE),
    ]
    code, view, err = _run(argv)
    assert code == 0, err
    assert view["compile"][0]["command_line"] == (
        "gcc -g --coverage --coverage --coverage -fcondition-coverage -c -O0 -o build/obj/mcdc.o src/app/mcdc.c"
    )
    measurement = view["measurement"]
    assert (measurement["file"], measurement["status"]) == (unit, "measured")
    assert (measurement["covered"], measurement["total"]) == (12, 30)


# --- the HTML report with the per-decision MC/DC detail (TOOL-REP-050) --------


def test_the_html_report_carries_the_per_decision_mcdc_detail(unit_dir: Path) -> None:
    """verifies: TOOL-REP-050 — the command-line run writes the detail."""
    _analysis_model(GCC14, "mcdc", unit_dir)
    report = unit_dir / "report.html"
    code, view, err = _run([*_argv(unit_dir), "--html", str(report)])
    assert code == 0, err
    assert view["html_report"] == str(report)
    html = report.read_text(encoding="utf-8")
    assert "<h2>MC/DC</h2>" in html
    assert "form: masking" in html
    assert "mechanism: gcc -fcondition-coverage" in html
    # The per-decision detail of the measured unit.
    assert "and2" in html and "nested" in html


def test_the_html_report_states_the_unavailable_reason(unit_dir: Path) -> None:
    """verifies: TOOL-REP-050, TOOL-COV-060 — the reason is shown, not hidden."""
    _analysis_model(GCC14, "mcdc", unit_dir)
    report = unit_dir / "report.html"
    code, _view, err = _run([*_argv(unit_dir, version=GCC_13), "--html", str(report)])
    assert code == 0, err
    html = report.read_text(encoding="utf-8")
    assert "MC/DC unmeasured: mcdc_not_available" in html


def test_without_the_html_option_no_report_is_written(unit_dir: Path) -> None:
    """verifies: TOOL-REP-050 — the option is what writes the report."""
    _analysis_model(GCC14, "mcdc", unit_dir)
    code, view, err = _run(_argv(unit_dir))
    assert code == 0, err
    assert "html_report" not in view
    assert not list(unit_dir.glob("*.html"))


def test_the_html_report_is_byte_stable(unit_dir: Path) -> None:
    """verifies: TOOL-REP-050 — no wall clock in the report."""
    _analysis_model(GCC14, "mcdc", unit_dir)
    first, second = unit_dir / "one.html", unit_dir / "two.html"
    assert _run([*_argv(unit_dir), "--html", str(first)])[0] == 0
    assert _run([*_argv(unit_dir), "--html", str(second)])[0] == 0
    assert first.read_text(encoding="utf-8") == second.read_text(encoding="utf-8")


def test_gzip_evidence_and_multiple_files_report_only_the_requested_unit(unit_dir: Path) -> None:
    import gzip

    payload = json.loads((unit_dir / "mcdc.gcov.json").read_bytes())
    other = {"file": "other.c", "lines": [{"line_number": 1, "count": 99}]}
    payload["files"].append(other)
    evidence = unit_dir / "multi.gcov.json.gz"
    evidence.write_bytes(gzip.compress(json.dumps(payload).encode()))
    report = unit_dir / "multi.html"
    code, _, err = _run([*_argv(unit_dir, analysis="no", gcov=str(evidence)), "--html", str(report)])
    assert code == 0, err
    html = report.read_text(encoding="utf-8")
    assert "other.c" not in html
    assert "Lines" in html and "Branches" in html and "Functions" in html
    assert "MC/DC outcomes" in html
    assert "No test results were supplied" in html


def test_a_relative_source_is_found_under_root_and_reported_as_given(
    unit_dir: Path, tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    """verifies: TOOL-COV-190 - the window reports a unit of a project that is not its working directory."""
    _analysis_model(unit_dir, "mcdc", unit_dir)
    monkeypatch.chdir(tmp_path_factory.mktemp("elsewhere"))
    code, view, err = _run([*_argv(unit_dir), "--root", str(unit_dir), "--html", str(unit_dir / "r.html")])
    assert code == 0, err
    assert view["measurement"]["file"] == "mcdc.c"
    assert str(unit_dir).replace("\\", "/") not in (unit_dir / "r.html").read_text(encoding="utf-8")

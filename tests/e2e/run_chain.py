"""Drive the sample project through analysis, coverage measurement, merge and report.

Inputs are the committed sample (tests/e2e/sample/) and the gcov captures from
the Docker gcc:14 run (tests/e2e/fixtures/run_A, run_B; commands in
tests/e2e/fixtures/README.md). Nothing here runs Docker, so the test suite can
check the chain without it.

Outputs go to the directory given with --out:
  analysis.json          analysis model of the three sample sources (libclang)
  runA_unit.html         per-run HTML report with MC/DC detail
  runB_unit.html
  merged.gcov.json       gcov document merged from both runs
  merged_unit.html       merged report
  summary.json           the measured numbers the tests compare against

Run from the repository root with the project virtualenv:

    .venv/Scripts/python.exe tests/e2e/run_chain.py --out tests/e2e/expected

Known gaps are recorded in docs/glm-night/overnight-20261204/e2e-findings.md.
"""

from __future__ import annotations

import argparse
import io
import json
import os
import tempfile
from pathlib import Path

from ectt.ana import frontend, persist
from ectt.cli.coverage_run import run_coverage_commands
from ectt.core.determinism import FixedClock
from ectt.core.fs import OutputRoot
from ectt.cov.gcov import read_gcov_document
from ectt.cov.merge import RunCoverage, merge_run_coverage

HERE = Path(__file__).resolve().parent
SAMPLE = HERE / "sample"
FIXTURES = HERE / "fixtures"
SAMPLE_SOURCES = ("unit.c", "dep.c", "driver.c")
COMPILER_VERSION = "gcc (GCC) 14.4.0"
CLOCK = "2026-12-05T00:00:00+00:00"


def build_analysis(out: Path) -> Path:
    # Parse from inside the sample folder with relative names: from any other
    # working directory the model came out with no decisions (see e2e-findings).
    previous = Path.cwd()
    os.chdir(SAMPLE)
    try:
        units = [frontend.parse(name, working_directory=SAMPLE) for name in SAMPLE_SOURCES]
        model = persist.assemble_analysis_model(units, clock=FixedClock(CLOCK), source_root=SAMPLE)
    finally:
        os.chdir(previous)
    with tempfile.TemporaryDirectory() as scratch:
        persist.write_analysis_model(OutputRoot(Path(scratch), source_roots=[SAMPLE]), "analysis.json", model)
        text = (Path(scratch) / "analysis.json").read_text(encoding="utf-8")
    (out / "analysis.json").write_text(text, encoding="utf-8", newline="\n")
    return out / "analysis.json"


def measure(analysis: Path, gcov: Path, html: Path) -> tuple[int, str, str]:
    """Run the coverage-run operation for unit.c (relative to the sample folder)."""
    stdout, stderr = io.StringIO(), io.StringIO()
    previous = Path.cwd()
    os.chdir(SAMPLE)
    try:
        code = run_coverage_commands(
            [
                "coverage-run",
                "--config",
                "gcc",
                "--source",
                "unit.c",
                "--analysis",
                str(analysis),
                "--gcov",
                str(gcov),
                "--version-text",
                COMPILER_VERSION,
                "--html",
                str(html),
            ],
            stdout=stdout,
            stderr=stderr,
        )
    finally:
        os.chdir(previous)
    return code, stdout.getvalue(), stderr.getvalue()


def run_summary(stdout_json: str) -> dict[str, object]:
    document = json.loads(stdout_json)
    measurement = document["measurement"]
    return {
        "complete": measurement["complete"],
        "covered": measurement["covered"],
        "decisions": [
            {
                "function": decision["function"],
                "expression": decision["expression"],
                "conditions_shown": sum(
                    bool(condition.get("seen_true")) + bool(condition.get("seen_false"))
                    for condition in decision["conditions"]
                ),
            }
            for decision in measurement["decisions"]
        ],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, required=True, help="directory for the outputs")
    args = parser.parse_args(argv)
    out: Path = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)

    analysis = build_analysis(out)
    summary: dict[str, object] = {}
    documents: dict[str, RunCoverage] = {}
    for run in ("A", "B"):
        gcov = FIXTURES / f"run_{run}" / "unit.gcov.json"
        code, stdout, stderr = measure(analysis, gcov, out / f"run{run}_unit.html")
        if code != 0:
            raise SystemExit(f"coverage-run failed for run {run}: {stderr.strip()}")
        summary[f"run_{run}"] = run_summary(stdout)
        documents[run] = RunCoverage(
            test_id=f"run_{run}",
            outcome="pass",
            completeness="complete",
            document=read_gcov_document(gcov.read_text(encoding="utf-8")),
        )

    merged = merge_run_coverage([documents["A"], documents["B"]])
    merged_path = out / "merged.gcov.json"
    merged_path.write_text(json.dumps(merged.document.to_dict(), indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    code, stdout, stderr = measure(analysis, merged_path, out / "merged_unit.html")
    if code != 0:
        raise SystemExit(f"coverage-run failed for the merged run: {stderr.strip()}")
    summary["merged"] = run_summary(stdout)

    (out / "summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

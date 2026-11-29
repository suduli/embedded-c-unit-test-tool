"""Mutation-style test runner for lane B item B5 (tests only; no src/ edits land).

Hand-written mutants (flip a comparison, drop a guard, fabricate a total,
overstate a wording) are applied to a TEMP COPY of ``src/`` (never to the
tree), the package's own test suite runs against the copy, and a mutant is
KILLED when any test fails or errors. pyproject's pytest ``pythonpath`` is
overridden so the shadow copy wins. Mechanism copied from
docs/glm-night/overnight-20261127/mutation_runner_ana_tch_bld.py (original
untouched), with the mutant set redirected at the MC/DC threshold and report
code this queue's items build on: ectt/cov/thresholds.py, ectt/cov/mcdc.py,
ectt/cov/merge.py, ectt/rep/html.py, ectt/rep/certification.py,
ectt/rep/model.py, ectt/prj/thresholds.py.

Usage:
    .venv/Scripts/python.exe docs/glm-night/overnight-20261129/mutation_runner_mcdc_thresholds.py [--only id[,id...]]
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
PY = REPO / ".venv" / "Scripts" / "python.exe"

# (id, judging suite, module relative to src, operator, find, replace)
MUTANTS: list[tuple[str, str, str, str, str, str]] = [
    # --- ectt.cov.thresholds (the mcdc metric and the threshold rules) ---
    ("COV-TH-1", "tests/cov", "ectt/cov/thresholds.py", "drop the mcdc metric",
     'THRESHOLD_METRICS: tuple[str, ...] = ("statements", "branches", "mcdc")',
     'THRESHOLD_METRICS: tuple[str, ...] = ("statements", "branches")'),
    ("COV-TH-2", "tests/cov", "ectt/cov/thresholds.py", "no data computes instead of refusing",
     "        if totals.total is None or totals.total == 0:",
     "        if False:"),
    ("COV-TH-3", "tests/cov", "ectt/cov/thresholds.py", "drop the upper range check",
     "        if self.minimum < 0 or self.minimum > 1:",
     "        if self.minimum < 0:"),
    # --- ectt.cov.mcdc (totals and direction restore) ---
    ("COV-MC-1", "tests/cov", "ectt/cov/mcdc.py", "an unmeasured result fabricates a total",
     '    if result.status != "measured" or result.covered is None or result.total is None:\n        return MetricTotals(covered=0, total=None)',
     "    return MetricTotals(covered=0, total=4)"),
    ("COV-MC-2", "tests/cov", "ectt/cov/mcdc.py", "drop the polarity restore",
     "        if source.negated:\n            true, false = false, true",
     "        pass"),
    ("COV-MC-3", "tests/cov", "ectt/cov/mcdc.py", "drop the ternary arm-swap rule",
     '    swappable = decision.kind == "ternary" and any(c.negated for c in written)',
     "    swappable = False"),
    ("COV-MERGE-1", "tests/cov", "ectt/cov/merge.py", "condition presence unions instead of intersecting",
     '    not_true = tuple(sorted(set(a.not_covered_true) & set(b.not_covered_true)))',
     '    not_true = tuple(sorted(set(a.not_covered_true) | set(b.not_covered_true)))'),
    # --- ectt.rep.html (the MC/DC section wording) ---
    ("REP-H-1", "tests/rep", "ectt/rep/html.py", "a False direction is worded 'never true'",
     '_DIRECTION_WORDS = {True: "shown", False: "not shown", None: "unknown"}',
     '_DIRECTION_WORDS = {True: "shown", False: "never true", None: "unknown"}'),
    ("REP-H-2", "tests/rep", "ectt/rep/html.py", "unmeasured decisions are dropped from the page",
     "    if result.unmeasured:",
     "    if False:"),
    # --- ectt.rep.certification (the MC/DC claim gate) ---
    ("REP-C-1", "tests/rep", "ectt/rep/certification.py", "the claim accepts an unmeasured result",
     '    if claim == "mcdc_measured":\n        if inputs.mcdc is None:\n            return "no MC/DC data is supplied"\n        if inputs.mcdc.status != _MEASURED:\n            reason = inputs.mcdc.reason or "the result states no reason"\n            return f"the supplied MC/DC result is unmeasured: {reason}"\n        return None',
     '    if claim == "mcdc_measured":\n        if inputs.mcdc is None:\n            return "no MC/DC data is supplied"\n        return None'),
    ("REP-C-2", "tests/rep", "ectt/rep/certification.py", "unique-cause reads as claimed",
     '        "unique_cause": _UNIQUE_CAUSE_NOT_CLAIMED,',
     '        "unique_cause": "claimed",'),
    # --- ectt.rep.model (the surrogate refusal) ---
    ("REP-M-1", "tests/rep", "ectt/rep/model.py", "identifiers skip the unencodable refusal",
     "    # A lone surrogate would surface later as a bare UnicodeEncodeError from\n    # the digest computation; refused here, by name, before anything digests.\n    refuse_unencodable(value, what)",
     "    pass"),
    # --- ectt.prj.thresholds (project-side configuration) ---
    ("PRJ-TH-1", "tests/prj", "ectt/prj/thresholds.py", "a float minimum is accepted silently",
     "    if isinstance(minimum, (bool, float)):",
     "    if False:"),
    ("PRJ-TH-2", "tests/prj", "ectt/prj/thresholds.py", "every metric is refused",
     "    for metric, minimum in metrics_raw.items():\n        if metric not in THRESHOLD_METRICS:",
     "    for metric, minimum in metrics_raw.items():\n        if metric in THRESHOLD_METRICS:"),
]


def _run(mutant_id: str, suite: str, shadow: Path) -> tuple[bool, str]:
    """Judge one shadow tree: True = the mutant is KILLED (a test failed).

    The shadow wins through PYTHONPATH (which CPython places ahead of the
    editable .pth's src entry) with pyproject's own ``pythonpath`` ini
    CLEARED via ``-o pythonpath=`` — otherwise the ini re-inserts the real
    ``src`` at sys.path front and the shadow never loads.
    """
    env = dict(os.environ)
    env["PYTHONPATH"] = f"{shadow.as_posix()}{os.pathsep}{(REPO / 'tools').as_posix()}"
    proc = subprocess.run(
        [str(PY), "-m", "pytest", suite, "-q", "-p", "no:cacheprovider", "-o", "pythonpath="],
        cwd=REPO, capture_output=True, text=True, timeout=900, env=env,
    )
    return proc.returncode != 0, proc.stdout[-2000:]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", default="")
    args = parser.parse_args()
    only = {part.strip() for part in args.only.split(",") if part.strip()}

    results: list[tuple[str, str, str]] = []
    shadow_root = Path(tempfile.mkdtemp(prefix="mut-mcdc-"))
    try:
        baseline: dict[str, bool] = {}
        for mutant_id, suite, module, operator, find, replace in MUTANTS:
            if only and mutant_id not in only:
                continue
            if suite not in baseline:
                baseline[suite] = _run("(baseline)", suite, REPO / "src")[0]
                if baseline[suite]:
                    print(f"BASELINE RED for {suite} - aborting")
                    return 2
            source = (REPO / "src" / module).read_text(encoding="utf-8")
            if source.count(find) != 1:
                print(f"{mutant_id}: find-string matches {source.count(find)} times (need 1) - SKIPPED")
                results.append((mutant_id, "INVALID", f"{source.count(find)} matches"))
                continue
            shadow = shadow_root / f"{mutant_id.replace('-', '_')}"
            shutil.copytree(REPO / "src", shadow)
            target = shadow / module
            target.write_text(source.replace(find, replace), encoding="utf-8")
            killed, tail = _run(mutant_id, suite, shadow)
            state = "KILLED" if killed else "SURVIVED"
            results.append((mutant_id, state, operator))
            print(f"{mutant_id}: {state} ({operator})")
            if not killed:
                print(tail)
    finally:
        shutil.rmtree(shadow_root, ignore_errors=True)
    killed = sum(1 for _i, state, _o in results if state == "KILLED")
    print(f"\n{killed}/{len(results)} killed")
    return 0


if __name__ == "__main__":
    sys.exit(main())

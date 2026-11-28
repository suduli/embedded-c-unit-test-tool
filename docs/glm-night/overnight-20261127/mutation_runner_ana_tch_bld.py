"""Mutation-style test runner for lane A item A5 (tests-only; no src/ edits land).

Hand-written mutants (flip a comparison or a gate, drop a guard or a
statement, swap an ordering, guess a match) are applied to a TEMP COPY of
``src/`` (never to the tree), the ana/tch/bld test suites run against the
copy, and a mutant is KILLED when any test fails or errors. pyproject's
pytest ``pythonpath`` is overridden so the shadow copy wins. Mechanism
copied from docs/glm-night/overnight-20261122/mutation_runner.py (original
untouched), with the mutant set redirected at the decision-extraction and
MC/DC-gate code A2-A4 build on: ectt/ana/decisions.py, ectt/tch/mcdc.py,
ectt/tch/gating.py, ectt/bld/crossbuild.py, ectt/bld/coverage_map.py.

Usage:
    python docs/glm-night/overnight-20261127/mutation_runner_ana_tch_bld.py [--only id[,id...]]
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
PY = REPO / ".venv" / "Scripts" / "python.exe"
TEST_DIRS = ["tests/ana", "tests/tch", "tests/bld"]

# (id, module relative to src, operator, find, replace)
MUTANTS: list[tuple[str, str, str, str, str]] = [
    # --- ectt.ana.decisions (decision extraction) ---
    ("ANA-DEC-1", "ectt/ana/decisions.py", "drop negation propagation",
     "            negated = not negated",
     "            negated = negated"),
    ("ANA-DEC-2", "ectt/ana/decisions.py", "flip constant marking",
     "        if node.kind.name in _CONSTANT_KINDS or node.kind.name in _UNEVALUATED:\n            return True",
     "        if node.kind.name in _CONSTANT_KINDS or node.kind.name in _UNEVALUATED:\n            return False"),
    ("ANA-DEC-3", "ectt/ana/decisions.py", "swap leaf order",
     "        return [leaf for operand in operands for leaf in self._leaves(operand, negated)]",
     "        return [leaf for operand in reversed(operands) for leaf in self._leaves(operand, negated)]"),
    ("ANA-DEC-4", "ectt/ana/decisions.py", "flip macro detection",
     "        if _spelling_position(node.extent.start) != expansion:\n            return True",
     "        if _spelling_position(node.extent.start) == expansion:\n            return True"),
    ("ANA-DEC-5", "ectt/ana/decisions.py", "drop repeated-macro numbering",
     '                found[i] = replace(condition, expression=f"{condition.expression} (part {part})")',
     "                pass"),
    # --- ectt.tch.mcdc (MC/DC capability gate) ---
    ("TCH-MCDC-1", "ectt/tch/mcdc.py", "flip family gate (GCC only)",
     '    if config.family != "gcc":',
     '    if config.family == "gcc":'),
    ("TCH-MCDC-2", "ectt/tch/mcdc.py", "flip declaration gate",
     '    if "mcdc" not in config.coverage_kinds:',
     '    if "mcdc" in config.coverage_kinds:'),
    ("TCH-MCDC-3", "ectt/tch/mcdc.py", "flip availability verdict",
     "    if not gate.supported:",
     "    if gate.supported:"),
    ("TCH-MCDC-4", "ectt/tch/mcdc.py", "drop limit pass-through",
     "        max_conditions=None if probe is None else probe.max_conditions,",
     "        max_conditions=None,"),
    ("TCH-MCDC-5", "ectt/tch/mcdc.py", "flip probe instrumented verdict",
     '        accepted = _LIMIT_WARNING not in output',
     '        accepted = _LIMIT_WARNING in output'),
    # --- ectt.tch.gating (version gate) ---
    ("TCH-GATE-1", "ectt/tch/gating.py", "flip version comparison",
     "    supported = version >= minimum",
     "    supported = version <= minimum"),
    ("TCH-GATE-2", "ectt/tch/gating.py", "flip unknown-family refusal",
     "    if minimum is None:",
     "    if minimum is not None:"),
    # --- ectt.bld.crossbuild (MC/DC application in the build plan) ---
    ("BLD-CROSS-1", "ectt/bld/crossbuild.py", "drop MC/DC flags when available",
     "            return mcdc.compile_flags if (mcdc is not None and mcdc.available) else ()",
     "            return ()"),
    ("BLD-CROSS-2", "ectt/bld/crossbuild.py", "flip availability gate in flag choice",
     "            return mcdc.compile_flags if (mcdc is not None and mcdc.available) else ()",
     "            return mcdc.compile_flags if (mcdc is not None and not mcdc.available) else ()"),
    ("BLD-CROSS-3", "ectt/bld/crossbuild.py", "drop version-evidence guard",
     "        if compiler_version_text is None:",
     "        if False and compiler_version_text is None:"),
    ("BLD-CROSS-4", "ectt/bld/crossbuild.py", "drop the MC/DC plan from the result",
     '    if gate is not None and "mcdc" in gate.granted:',
     "    if False and gate is not None and \"mcdc\" in gate.granted:"),
    # --- ectt.bld.coverage_map (unit path -> gcov file name) ---
    ("BLD-MAP-1", "ectt/bld/coverage_map.py", "flip working-directory match",
     "            if (tail is not None and tail == unit) or under_root:",
     "            if (tail is not None and tail != unit) or under_root:"),
    ("BLD-MAP-2", "ectt/bld/coverage_map.py", "weaken ambiguity refusal",
     "    if len(matches) > 1:",
     "    if len(matches) > 2:"),
    ("BLD-MAP-3", "ectt/bld/coverage_map.py", "guess a basename match",
     '''    if basename_matches:
        listed = ", ".join(basename_matches)
        raise GcovFileMapError(
            f"no gcov file records unit path '{unit}'; files sharing its basename "
            f"({listed}) are recorded under other paths and are never guessed",
            reason="no_match",
            unit=unit_path,
        )''',
     "    if basename_matches:\n        return basename_matches[0]"),
    ("BLD-MAP-4", "ectt/bld/coverage_map.py", "flip empty-unit-path guard",
     "    if not unit:",
     "    if unit:"),
]


def _apply(src_copy: Path, module: str, find: str, replace: str) -> bool:
    target = src_copy / module
    text = target.read_text(encoding="utf-8")
    count = text.count(find)
    if count != 1:
        return False
    target.write_text(text.replace(find, replace, 1), encoding="utf-8", newline="")
    return True


def _run_tests(pythonpath: str) -> tuple[int, str]:
    override = os.pathsep.join([pythonpath, "tools"])
    env = dict(os.environ)
    env["PYTHONPATH"] = pythonpath
    proc = subprocess.run(
        [str(PY), "-m", "pytest", "-q", "-p", "no:cacheprovider", "--no-header", "-x", "-o", f"pythonpath={override}", *TEST_DIRS],
        cwd=REPO,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
        timeout=600,
    )
    return proc.returncode, (proc.stdout + proc.stderr)[-4000:]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", default="")
    args = parser.parse_args()
    only = {item.strip() for item in args.only.split(",") if item.strip()}

    code, tail = _run_tests(str(REPO / "src"))
    if code != 0:
        print("BASELINE RED - aborting; the suite must be green before mutating.")
        print(tail)
        return 2

    results: list[dict[str, object]] = []
    with tempfile.TemporaryDirectory(prefix="ectt-mutation-") as tmp:
        base_src = Path(tmp) / "src"
        for mutant_id, module, operator, find, replace in MUTANTS:
            if only and mutant_id not in only:
                continue
            shutil.copytree(REPO / "src", base_src, dirs_exist_ok=True)
            if not _apply(base_src, module, find, replace):
                results.append({"id": mutant_id, "state": "BAD-MUTANT", "module": module, "operator": operator})
                continue
            code, tail = _run_tests(str(base_src))
            first_failure = ""
            for line in tail.splitlines():
                if line.startswith("FAILED ") or line.startswith("ERROR "):
                    first_failure = line.strip()
                    break
            results.append(
                {
                    "id": mutant_id,
                    "state": "KILLED" if code != 0 else "SURVIVED",
                    "module": module,
                    "operator": operator,
                    "evidence": first_failure or f"exit={code}",
                }
            )

    killed = sum(1 for r in results if r["state"] == "KILLED")
    survived = [r for r in results if r["state"] == "SURVIVED"]
    scored = [r for r in results if r["state"] in ("KILLED", "SURVIVED")]
    print(json.dumps(results, indent=1))
    print(f"\nKILL RATE: {killed}/{len(scored)} = {killed / len(scored) if scored else 0:.0%}")
    for survivor in survived:
        print(f"SURVIVOR: {survivor['id']} ({survivor['module']}, {survivor['operator']})")
    return 0


if __name__ == "__main__":
    sys.exit(main())

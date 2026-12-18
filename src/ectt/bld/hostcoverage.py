"""Opt-in host GCC coverage collection; every build uses a fresh private directory."""
from __future__ import annotations

import re
import subprocess
from pathlib import Path
from typing import Any

from ectt.core.text import message as text_for
from ectt.cov import read_gcov_document
from ectt.cov.merge import RunCoverage, merge_run_coverage

PUBLISHED = "ectt-coverage.gcov.json"


def _invoke(command: list[str], cwd: Path) -> str:
    try:
        result = subprocess.run(command, cwd=cwd, capture_output=True, text=True,
                                encoding="utf-8", errors="replace", timeout=30, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ValueError(text_for("bld.hostcoverage.tool_failed", exc=exc)) from exc
    if result.returncode:
        raise ValueError(text_for("bld.hostcoverage.tool_exit", code=result.returncode, detail=result.stderr.strip()))
    return result.stdout


def probe(directory: Path) -> dict[str, Any]:
    gcc = _invoke(["gcc", "-dumpfullversion"], directory).strip()
    gcov_lines = _invoke(["gcov", "--version"], directory).splitlines()
    gcov = gcov_lines[0] if gcov_lines else ""
    if not re.fullmatch(r"\d+\.\d+(?:\.\d+)?", gcc) or not gcov.strip():
        raise ValueError(text_for("bld.hostcoverage.invalid_version", gcc=gcc, gcov=gcov))
    version = re.search(r"\b(\d+)\.(\d+)(?:\.(\d+))?\b", gcov)
    if not version or version.group(0) != gcc:
        raise ValueError(text_for("bld.hostcoverage.version_mismatch", gcc=gcc, gcov=gcov))
    available = int(gcc.split(".")[0]) >= 14
    return {"gcc_version": gcc, "gcov_version": version.group(0),
            "mcdc_available": available, "mcdc_reason": None if available else "mcdc_not_available"}


def flags(evidence: dict[str, Any]) -> tuple[str, ...]:
    return ("--coverage", *(("-fcondition-coverage",) if evidence["mcdc_available"] else ()))


def collect(directory: Path, evidence: dict[str, Any]) -> bytes:
    notes = sorted(directory.glob("*.gcno"))
    if not notes or not any(directory.glob("*.gcda")):
        raise ValueError(text_for("bld.hostcoverage.no_profiles"))
    documents = []
    for note in notes:
        _invoke(["gcov", "--json-format", "--branch-probabilities",
                 *(("--conditions",) if evidence["mcdc_available"] else ()), str(note)], directory)
        # gcov emits one document per object; consume immediately to avoid basename collisions.
        emitted = sorted(directory.glob("*.gcov.json.gz"))
        if not emitted:
            raise ValueError(text_for("bld.hostcoverage.no_document", name=note.name))
        for path in emitted:
            documents.append(read_gcov_document(path.read_bytes()))
            path.unlink()
    merged = merge_run_coverage(tuple(
        RunCoverage(str(i), "pass", "complete", document) for i, document in enumerate(documents)
    )).document
    return merged.to_json_bytes()

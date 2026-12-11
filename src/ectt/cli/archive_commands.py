"""Commands over archive records.

``archive-export`` bundles one verification run into a self-contained record
(TOOL-PRJ-100); ``archive-verify`` says whether this tool version can
reproduce it (TOOL-PRJ-110).

Satisfies: TOOL-PRJ-100, TOOL-PRJ-110, TOOL-CIC-010.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, TextIO

from ectt.cli.exit_codes import EXIT_SUCCESS, EXIT_TOOL_ERROR
from ectt.core.determinism import SystemClock, canonical_json
from ectt.core.provenance import tool_version
from ectt.core.text import message as text_for
from ectt.prj.archive import (
    build_archive_record,
    dump_archive_record,
    verify_archive_record,
)
from ectt.prj.project import Project
from ectt.prj.yaml_adapter import RestrictedYamlAdapter
from ectt.rep.from_archive import result_set_from_dict
from ectt.rep.model import coverage_entry

__all__ = [
    "HANDLERS",
    "run_archive_export_command",
    "run_archive_verify_command",
]


def _read(path: str | Path) -> str:
    return Path(path).read_text(encoding="utf-8")


def _coverage(path: str) -> list[dict[str, Any]]:
    entries = json.loads(_read(path))
    if not isinstance(entries, list) or not all(isinstance(entry, dict) for entry in entries):
        raise ValueError(text_for("cli.archive.coverage_must_be_a_list"))
    for entry in entries:
        coverage_entry(str(entry["unit"]), entry["covered"], entry["total"])
    return entries


def run_archive_export_command(args: argparse.Namespace, stdout: TextIO) -> int:
    """Write the record, then print its content-derived id."""
    adapter = RestrictedYamlAdapter()
    project = Project.open(args.root)
    record = build_archive_record(
        configuration=adapter.load(_read(project.marker_path)),
        clock=SystemClock(),
        test_cases=adapter.load(_read(args.test_cases)) if args.test_cases else None,
        result_set=result_set_from_dict(json.loads(_read(args.results))) if args.results else None,
        coverage=_coverage(args.coverage) if args.coverage else (),
    )
    Path(args.out).write_bytes(dump_archive_record(record).encode("utf-8"))
    stdout.write(canonical_json({"archive_id": record.archive_id}))
    return EXIT_SUCCESS


def run_archive_verify_command(args: argparse.Namespace, stdout: TextIO) -> int:
    """Print the verdict; succeed only when the record is reproducible here."""
    verdict = verify_archive_record(_read(args.archive), current_tool_version=tool_version())
    stdout.write(canonical_json(verdict.to_dict()))
    return EXIT_SUCCESS if verdict.verdict == "reproducible" else EXIT_TOOL_ERROR


HANDLERS = {
    "archive-export": run_archive_export_command,
    "archive-verify": run_archive_verify_command,
}

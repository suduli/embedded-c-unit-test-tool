"""``analyze``: a compilation database in, an analysis model out.

Satisfies: TOOL-PAR-100, TOOL-PAR-130.
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path
from typing import TextIO

from ectt.ana.cache import AnalysisCache
from ectt.ana.driver import analyze_database
from ectt.ana.fallback import navigation_symbols
from ectt.ana.frontend import get_libclang_version
from ectt.ana.persist import (
    SCHEMA_VERSION_CURRENT,
    assemble_analysis_model,
    write_analysis_model,
)
from ectt.ana.sysincludes import probe_system_include_dirs
from ectt.cli.exit_codes import EXIT_SUCCESS, EXIT_TOOL_ERROR
from ectt.cli.output_roots import protected_roots
from ectt.core.determinism import SystemClock, canonical_json
from ectt.core.fs import OutputRoot
from ectt.core.provenance import tool_version
from ectt.ing.compdb_adapter import load_compdb

__all__ = [
    "HANDLERS",
    "run_analyze_command",
]

_ANALYSIS_NAME = "analysis.json"
#: Below this many entries, starting worker processes costs more than it saves.
_PARALLEL_FROM = 8
#: Each worker holds a libclang index, so memory and not only cores limits their number.
_MAX_JOBS = 8


def run_analyze_command(args: argparse.Namespace, stdout: TextIO) -> int:
    """Analyse every C entry and write the model; fail when any unit failed."""
    root = Path(args.root).resolve()
    database = load_compdb(args.compdb, project_root=root)
    output = OutputRoot(args.output, source_roots=protected_roots(Path(args.output), root, []))
    includes = probe_system_include_dirs(args.system_headers_from) if args.system_headers_from else ()
    # The last two drop units cached wrongly: without decision texts (a relative path read from the
    # wrong place), or with a typedef-named record recorded as tagged (#579).
    versions = [tool_version(), get_libclang_version(), SCHEMA_VERSION_CURRENT, "decision-text-2", "tagless-1"]
    cache = AnalysisCache(output, root, versions)
    jobs = min(os.cpu_count() or 1, _MAX_JOBS) if len(database) >= _PARALLEL_FROM else 1
    run = analyze_database(database, root, system_include_dirs=includes, cache=cache, jobs=jobs)
    model = assemble_analysis_model(run.units, clock=SystemClock(), source_root=root)
    written = write_analysis_model(output, _ANALYSIS_NAME, model)
    failed = [
        {"path": unit.path, "reason": unit.failure.reason if unit.failure else "unit_analysis_failed"}
        for unit in model.units
        if unit.status == "failed"
    ]
    # A text scan of what libclang could not parse, for finding one's way; never model data.
    navigation = {
        item["path"]: navigation_symbols((root / item["path"]).read_text(encoding="utf-8", errors="replace"))
        for item in failed
        if (root / item["path"]).is_file()
    }
    stdout.write(
        canonical_json(
            {
                "analysis": str(written),
                "analysed": [unit.path for unit in model.units if unit.status != "failed"],
                "failed": failed,
                **({"navigation_only": navigation} if navigation else {}),
                "skipped": [{"path": path, "reason": reason} for path, reason in run.skipped],
                **({"warnings": cache.warnings} if cache.warnings else {}),
            }
        )
    )
    # Partial results are written, but a failed unit never exits 0 (TOOL-NFR-090).
    return EXIT_TOOL_ERROR if failed or not model.units else EXIT_SUCCESS


HANDLERS = {
    "analyze": run_analyze_command,
}

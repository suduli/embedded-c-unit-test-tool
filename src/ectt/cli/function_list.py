# implements: TOOL-UIX-030, TOOL-UIX-110
"""``function-list``: every function of an analysis, described by the C keywords it uses.

Satisfies: TOOL-UIX-030, TOOL-UIX-110.
"""

from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path
from typing import Any, TextIO

from ectt.ana.keywords import (
    GROUP_OF,
    PATH_WORDS,
    blanked,
    meaning,
    paths_in,
    words_behind,
    words_in,
)
from ectt.ana.model import AnalysisUnit, FunctionModel, TypeModel
from ectt.ana.persist import read_analysis_model
from ectt.cli.exit_codes import EXIT_SUCCESS
from ectt.core.determinism import canonical_json

__all__ = ["HANDLERS"]


def _entry(
    unit: AnalysisUnit, function: FunctionModel, types: dict[str, TypeModel], source: str, code: str
) -> dict[str, Any]:
    first = function.start_line or function.location.line
    last = function.end_line or first
    body = code.splitlines()[first - 1 : last]
    head = "\n".join(body).partition("{")[0]
    signature = " ".join(head.split())
    named = {variable.name: variable.type for variable in unit.global_variables}
    behind = {"": function.return_type, **{p.name: p.type for p in function.parameters}}
    behind |= {g.name: named[g.name] for g in function.globals if g.name in named}
    words = {name: words_behind(ref, types) for name, ref in behind.items()}
    used = {*words_in(code, first, last), *(word for found in words.values() for word in found)}
    paths = [(word, line, text) for word, line, text in paths_in(source, code, first, last)]
    # ``?:`` is no keyword, so the text scan leaves it to the analysis.
    paths += [("?:", d.line, d.expression) for d in unit.decisions or () if d.function == function.name and d.kind == "ternary"]
    return {
        "unit": unit.path,
        "name": function.name,
        "line": function.location.line,
        "end_line": last,
        "signature": signature,
        "static": function.linkage == "internal",
        "callers": sorted({f.name for f in unit.functions if any(c.callee == function.name for c in f.calls)}),
        "calls_outside": sorted({c.callee for c in function.calls if c.classification == "external"}),
        "keywords": [word for word in GROUP_OF if word in used],
        "words": words,
        "paths": [{"keyword": word, "line": line, "text": text} for word, line, text in sorted(paths, key=lambda p: p[1])],
    }


def run_function_list_command(args: argparse.Namespace, stdout: TextIO) -> int:
    model = read_analysis_model(args.analysis)
    functions: list[dict[str, Any]] = []
    for unit in model.units:
        try:
            source = (Path(args.root) / unit.path).read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n")
        except OSError:
            continue  # analysed before, gone now: ``analyze`` says so when it runs again
        code = blanked(source)
        functions += [_entry(unit, function, model.types, source, code) for function in unit.functions]
    uses = Counter(word for function in functions for word in function["keywords"])
    stdout.write(canonical_json({
        "functions": functions,
        "keywords": [
            {"keyword": word, "group": group, "meaning": meaning(word), "functions": uses[word]}
            for word, group in GROUP_OF.items() if uses[word]
        ],
        "path_keywords": [*PATH_WORDS, "?:"],
        "failed": [
            {"path": unit.path, "message": unit.failure.message if unit.failure else ""}
            for unit in model.units if unit.status == "failed"
        ],
    }))
    return EXIT_SUCCESS


HANDLERS = {"function-list": run_function_list_command}

# implements: TOOL-HAR-040, TOOL-STB-010, TOOL-CIC-030
"""The ``generate-harness`` CLI command: harness and stubs for one unit (WP-CLI-A3).

Reads an analysis model, selects the unit by its recorded path, and writes
``<stem>/harness.c`` and, when stub signatures are given, ``<stem>/stubs.c``
into the output root (see ``ectt.gen.harness_run``). The arguments come from
the engine catalogue (``generate-harness``).

Exit codes follow the stable table in ``ectt.cli.exit_codes``: 0 on success;
a refusal (unknown unit, a stub that is not an external callee, a conflicting
regeneration, an edited stub file) is a tool error, exit 1, and nothing is
written. Usage errors exit 2.

Run as ``python -m ectt.cli.generate_harness``.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, TextIO

from ectt.ana.model import AnalysisModel
from ectt.ana.persist import read_analysis_model
from ectt.api.catalogue import default_catalogue
from ectt.cli.exit_codes import EXIT_SUCCESS, EXIT_USAGE, exit_code_for_category
from ectt.cli.generator import add_operation_arguments
from ectt.cli.output_roots import protected_roots
from ectt.core.determinism import canonical_json
from ectt.core.errors import EcttError
from ectt.core.fs import OutputRoot
from ectt.core.text import message as text_for
from ectt.gen.errors import GenError
from ectt.gen.harness_run import external_direct_callees, write_harness_and_stubs
from ectt.gen.stubs import FunctionSignature
from ectt.tcm.datacases import load_test_cases_file

__all__ = [
    "GENERATE_HARNESS_COMMAND",
    "build_generate_harness_parser",
    "execute_generate_harness",
    "run_generate_harness_command",
]

GENERATE_HARNESS_COMMAND = "generate-harness"
#: Beside the harness: the ``--stubs`` and ``--headers`` it was made with, for ``--reuse-stubs``.
STUB_RECORD = "generate.json"


def _load_json(text: str, what: str) -> Any:
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise GenError(text_for("cli.generate_harness.is_not_valid_json", what=what, exc=exc), reason="invalid_json") from exc


def _signatures(text: str | None) -> tuple[FunctionSignature, ...]:
    if text is None:
        return ()
    data = _load_json(text, "--stubs")
    if not isinstance(data, list):
        raise GenError(text_for("cli.generate_harness.stubs_must_be_a_json"), reason="invalid_stub_spec")
    signatures: list[FunctionSignature] = []
    for entry in data:
        if not isinstance(entry, dict):
            raise GenError(text_for("cli.generate_harness.each_stubs_entry_must_be"), reason="invalid_stub_spec")
        parameters = entry.get("parameters", [])
        if not isinstance(parameters, list) or not all(
            isinstance(pair, list) and len(pair) == 2 and all(isinstance(v, str) for v in pair)
            for pair in parameters
        ):
            raise GenError(
                text_for("cli.generate_harness.each_stub_s_parameters_must"),
                reason="invalid_stub_spec",
            )
        signatures.append(
            FunctionSignature(
                name=str(entry.get("name", "")),
                return_type=str(entry.get("return_type", "")),
                parameters=tuple((pair[0], pair[1]) for pair in parameters),
            )
        )
    return tuple(signatures)


def _auto_stubs(model: AnalysisModel, unit_path: str) -> tuple[str, list[str]]:
    """``--stubs auto``: the ``--stubs`` JSON and the headers for every external direct callee (#497)."""
    known = {p.name: p for unit in model.units if unit.path == unit_path for p in unit.external_prototypes}
    wanted = external_direct_callees(model, unit_path)
    unknown = [name for name in wanted if name not in known]
    if unknown:
        raise GenError(
            text_for("cli.generate_harness.no_prototype", names=", ".join(unknown)), reason="no_prototype"
        )
    refused = [f"{name} ({known[name].unsupported})" for name in wanted if known[name].unsupported]
    if refused:
        raise GenError(
            text_for("cli.generate_harness.cannot_stub", names=", ".join(refused)), reason="cannot_stub"
        )
    entries = [
        {"name": name, "return_type": known[name].return_type, "parameters": [list(p) for p in known[name].parameters]}
        for name in wanted
    ]
    return json.dumps(entries, sort_keys=True), sorted({h for name in wanted if (h := known[name].header)})


def _headers(text: str | None) -> tuple[str, ...]:
    if text is None:
        return ()
    data = _load_json(text, "--headers")
    if not isinstance(data, list) or not all(isinstance(h, str) for h in data):
        raise GenError(text_for("cli.generate_harness.headers_must_be_a_json"), reason="invalid_headers")
    return tuple(data)


def build_generate_harness_parser() -> argparse.ArgumentParser:
    """The parser for ``generate-harness``, with its arguments from the catalogue."""
    parser = argparse.ArgumentParser(
        prog="ectt",
        description=text_for("cli.generate_harness.write_a_unit_s_harness"),
    )
    subparsers = parser.add_subparsers(dest="operation", metavar="OPERATION")
    operation = default_catalogue().get(GENERATE_HARNESS_COMMAND)
    run = subparsers.add_parser(GENERATE_HARNESS_COMMAND, help=operation.summary)
    add_operation_arguments(run, operation)
    return parser


def run_generate_harness_command(
    argv: list[str] | None = None,
    *,
    stdout: TextIO | None = None,
    stderr: TextIO | None = None,
) -> int:
    """Parse and run one ``generate-harness`` invocation; stable exit codes."""
    out = stdout if stdout is not None else sys.stdout
    err = stderr if stderr is not None else sys.stderr
    parser = build_generate_harness_parser()
    try:
        namespace = parser.parse_args(list(argv) if argv is not None else None)
    except SystemExit as exc:
        return int(exc.code or 0)
    if namespace.operation is None:
        parser.print_usage(file=err)
        return EXIT_USAGE
    try:
        return execute_generate_harness(namespace, out)
    except EcttError as exc:
        print(text_for("cli.error_line", exc=exc), file=err)
        return exit_code_for_category(exc.category)
    except (ValueError, OSError) as exc:
        print(text_for("cli.error_line", exc=exc), file=err)
        return exit_code_for_category("api")


def execute_generate_harness(namespace: argparse.Namespace, stdout: TextIO) -> int:
    """Run a parsed ``generate-harness`` command and print its summary."""
    analysis = Path(namespace.analysis)
    model = read_analysis_model(analysis)
    saved = Path(namespace.output) / Path(namespace.unit).stem / STUB_RECORD
    stubs_text, headers_text = namespace.stubs, namespace.headers
    if namespace.reuse_stubs and stubs_text is None and saved.is_file():
        recorded = _load_json(saved.read_text(encoding="utf-8"), STUB_RECORD)
        if not isinstance(recorded, dict) or recorded.get("schema_version") != "1":
            raise GenError(text_for("cli.generate_harness.bad_stub_record", path=saved), reason="invalid_stub_spec")
        stubs_text, headers_text = recorded.get("stubs"), headers_text or recorded.get("headers")
    if stubs_text == "auto":
        stubs_text, found = _auto_stubs(model, namespace.unit)
        if headers_text is None and found:
            headers_text = json.dumps(found)
    stubs = _signatures(stubs_text)
    headers = _headers(headers_text)
    cases = () if namespace.test_cases is None else load_test_cases_file(namespace.test_cases).cases
    output = OutputRoot(
        namespace.output,
        source_roots=protected_roots(Path(namespace.output), analysis.resolve().parent, []),
    )
    result = write_harness_and_stubs(
        model,
        unit_path=namespace.unit,
        output=output,
        stubs=stubs,
        headers=headers,
        cases=cases,
        expose_statics=namespace.expose_statics,
    )
    if stubs_text is not None:
        output.write_text(
            f"{result.directory}/{STUB_RECORD}",
            canonical_json({"schema_version": "1", "stubs": stubs_text, "headers": headers_text}),
        )
    summary = {
        "directory": result.directory,
        "harness_regenerated": result.harness_regenerated,
        "stubbed": list(result.stubbed),
        "unit": result.unit,
        "unstubbed": list(result.unstubbed),
        "written": list(result.written),
    }
    if namespace.test_cases is not None:
        summary["cases"] = list(result.cases)
        summary["stale_digests"] = list(result.stale_digests)
    print(json.dumps(summary, sort_keys=True, indent=1), file=stdout)
    return EXIT_SUCCESS


if __name__ == "__main__":
    sys.exit(run_generate_harness_command(sys.argv[1:]))

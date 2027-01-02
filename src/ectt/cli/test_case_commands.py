# implements: TOOL-UIX-150, TOOL-UIX-010
"""Commands over data-driven test cases: ``test-case-form``, ``test-case-show``, ``test-case-save``.

Satisfies: TOOL-UIX-150, TOOL-UIX-010.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path
from typing import Any, TextIO

from ectt.ana.model import AnalysisModel, AnalysisUnit, FunctionModel
from ectt.ana.persist import read_analysis_model
from ectt.cli.errors import CliError
from ectt.cli.exit_codes import EXIT_SUCCESS
from ectt.core.determinism import canonical_json
from ectt.core.errors import EcttError
from ectt.core.text import message as text_for
from ectt.gen.datacase import global_refusal, variables_by_name
from ectt.gen.errors import GenError
from ectt.gen.globals import resolve_global_exposures, spell_type
from ectt.gen.harness_run import external_direct_callees
from ectt.gen.stubctl import (
    _IDENTIFIER,
    STUB_MODES,
    _checked_value,
    out_parameter_names,
    render_stub_setup,
)
from ectt.gen.stubs import FunctionSignature
from ectt.gen.testbody import argument_refusal, scalar_kind
from ectt.prj.errors import InvalidRelativePathError, ProjectConfinementError
from ectt.prj.paths import validate_project_path
from ectt.prj.project import Project
from ectt.prj.yaml_adapter import RestrictedYamlAdapter, detect_yaml_comments
from ectt.rep.tree import unit_key
from ectt.tcm.datacases import (
    DataDrivenTestCase,
    StubSpec,
    TestCasesFile,
    dump_test_cases_document,
    load_test_cases_file,
    parse_call_order,
    parse_stub,
    parse_test_cases_document,
    save_test_cases_file,
    stub_to_dict,
)
from ectt.tcm.edit import CaseEdit, apply_edits
from ectt.tcm.errors import TcmError
from ectt.tcm.valueshape import parameter_shape, shape_of

__all__ = ["HANDLERS"]

_REQUIRED = ("id", "unit", "function")
_MAPS = {
    "parameters": "parameters", "globals": "global_inits",
    "expected_globals": "global_finals", "expected_out_parameters": "out_parameters",
    "tolerances": "tolerances",
}
_EDIT_KEYS = frozenset({*_REQUIRED, *_MAPS, "return", "copy_of", "robustness", "stubs", "call_order"})
#: generate-harness refuses a value holding one of these, so such a case is not written.
_NOT_IN_A_VALUE = re.compile("[\x7f-\x84\x86-\x9f\ufffe\uffff]")


def _posix(path: str) -> str:
    text = path.replace("\\", "/")
    while text.startswith("./"):
        text = text[2:]
    return text


# -- test-case-form ------------------------------------------------------------


def _function(
    analysis: str, unit_path: str, name: str
) -> tuple[AnalysisModel, AnalysisUnit, FunctionModel]:
    model = read_analysis_model(analysis)
    unit = next((u for u in model.units if u.path == unit_path), None)
    if unit is None:
        raise CliError(text_for("cli.test_case.unknown_unit", unit=unit_path), reason="unknown_unit")
    if unit.status == "failed":
        raise CliError(text_for("cli.test_case.failed_unit", unit=unit_path), reason="failed_unit")
    function = next((f for f in unit.functions if f.name == name), None)
    if function is None:
        raise CliError(text_for("cli.test_case.unknown_function", function=name, unit=unit_path), reason="unknown_function")
    if function.linkage == "internal":
        raise CliError(text_for("cli.test_case.static_function", function=name), reason="static_function")
    return model, unit, function


def _stubs(model: AnalysisModel, unit: AnalysisUnit) -> list[dict[str, Any]]:
    """What the unit's harness stubs, and what a case can say about each (TOOL-UIX-180)."""
    prototypes = {p.name: p for p in unit.external_prototypes}
    listed = []
    for name in external_direct_callees(model, unit.path):
        found = prototypes.get(name)
        entry: dict[str, Any] = {
            "name": name, "return": "", "return_why_not": "", "outs": [], "args": [], "why_not": "",
        }
        listed.append(entry)
        if found is None or found.unsupported:
            entry["why_not"] = found.unsupported if found else "the analysis records no prototype"
            continue
        signature = FunctionSignature(name, found.return_type, found.parameters)
        entry["return"] = "" if found.return_type.strip() == "void" else found.return_type
        try:
            render_stub_setup(signature, StubSpec(name, "default"), types=model.types)
        except GenError as exc:
            entry["why_not"] = exc.message
            continue
        entry["outs"] = list(out_parameter_names(signature, types=model.types))
        entry["args"] = [p for c_type, p in found.parameters if not argument_refusal(c_type, model.types)[1]]
        if entry["return"]:
            try:
                render_stub_setup(signature, StubSpec(name, "fixed", ("0",)), types=model.types)
            except GenError as exc:
                entry["return_why_not"] = exc.message
    return listed


def run_test_case_form_command(args: argparse.Namespace, stdout: TextIO) -> int:
    """What a case of the function can hold: the columns of a table of its cases."""
    model, unit, function = _function(args.analysis, args.unit, args.function)
    types = model.types
    variables = variables_by_name(resolve_global_exposures(unit, types))
    type_refs = {variable.name: variable.type for variable in unit.global_variables}
    accessed = []
    for name in sorted({access.name for access in function.globals}):
        variable = variables.get(name)
        ref = type_refs.get(name, "")
        init = global_refusal(name, variable, types, is_input=True, type_ref=ref, whole=True)
        final = global_refusal(name, variable, types, is_input=False, type_ref=ref, whole=True)
        refusal = init or final
        accessed.append(
            {
                "name": name,
                "type": (variable.c_type if variable else "") or "?",
                "input": init is None,
                "expected": final is None,
                "why_not": refusal[1] if refusal else "",
                "needs_tolerance": variable is not None and scalar_kind(variable.c_type, types) == "float",
                "shape": shape_of(ref, types),
            }
        )
    returns = spell_type(function.return_type, types) or "?"
    parameters = []
    for p in function.parameters:
        shape = parameter_shape(p.type, types)
        parameters.append(
            {
                "name": p.name,
                "type": spell_type(p.type, types) or "?",
                "usable": shape["kind"] != "unsupported",
                "output": shape.get("output", False),
                "shape": shape,
            }
        )
    stdout.write(
        canonical_json(
            {
                "unit": unit.path,
                "function": function.name,
                "parameters": parameters,
                "globals": accessed,
                "return": "" if returns == "void" else returns,
                "return_comparable": scalar_kind(returns, types) is not None,
                "return_shape": shape_of(function.return_type, types),
                "return_needs_tolerance": scalar_kind(returns, types) == "float",
                "stubs": _stubs(model, unit),
            }
        )
    )
    return EXIT_SUCCESS


# -- test-case-show and test-case-save -----------------------------------------


def _case_path(root: Path, file: str) -> tuple[str, Path]:
    """``file`` as a ``tests/**/*.tests`` path really inside the project, or a refusal."""
    refused = CliError(text_for("cli.test_case.not_a_file", file=file), reason="not_a_test_case_file")
    try:
        relative = validate_project_path(file)
    except (InvalidRelativePathError, ProjectConfinementError):
        raise refused from None
    path = root / relative
    if not (relative.startswith("tests/") and relative.endswith(".tests")):
        raise refused
    if not path.resolve().is_relative_to(root.resolve() / "tests"):
        raise refused
    return relative, path


def _other_files(root: Path) -> tuple[list[tuple[str, tuple[DataDrivenTestCase, ...]]], list[str]]:
    """``(every readable .tests file and its cases, the files that cannot be read)``."""
    found, unreadable = [], []
    for path in sorted((root / "tests").rglob("*.tests")):
        name = path.relative_to(root).as_posix()
        try:
            found.append((name, load_test_cases_file(path).cases))
        except (EcttError, OSError, ValueError):
            unreadable.append(name)
    return found, unreadable


def _all_readable(unreadable: list[str]) -> None:
    """Refuse where a unit's file or a new id cannot be chosen without reading every file."""
    if unreadable:
        raise CliError(text_for("cli.test_case.unreadable", files=", ".join(unreadable)), reason="unreadable_test_cases")


def _read(path: Path) -> tuple[str, int, TestCasesFile]:
    """``(digest of the bytes, comment count, document)``; a missing file is an empty one."""
    if not path.exists():
        return "", 0, TestCasesFile(1, ())
    data = path.read_bytes()
    text = data.decode("utf-8")
    document = parse_test_cases_document(RestrictedYamlAdapter().load(text, path=path), path=path)
    return hashlib.sha256(data).hexdigest(), len(detect_yaml_comments(text)), document


def _shown(case: DataDrivenTestCase) -> dict[str, Any]:
    return {
        "id": case.case_id,
        "unit": case.unit,
        "function": case.function,
        "stale": case.stale,
        "author": case.origin.author,
        "parameters": dict(case.inputs.parameters),
        "globals": dict(case.inputs.global_inits),
        "return": case.expected.return_value,
        "expected_globals": dict(case.expected.global_finals),
        "expected_out_parameters": dict(case.expected.out_parameters),
        "stubs": [stub.name for stub in case.stubs],
        "stub_specs": {stub.name: stub_to_dict(stub) for stub in case.stubs},
        "call_order": list(case.expected.call_order),
        "tolerances": {target: spec.get("absolute", "") for target, spec in case.expected.comparison.items()},
    }


def _view(root: Path, file: str, path: Path, unit: str | None) -> dict[str, Any]:
    digest, comments, document = _read(path)
    view: dict[str, Any] = {
        "file": file,
        "digest": digest,
        "comments": comments,
        "cases": [_shown(case) for case in document.cases],
    }
    if unit:
        holding = {
            name: [case.case_id for case in cases if _posix(case.unit) == _posix(unit)]
            for name, cases in _other_files(root)[0]
        }
        view["unit_files"] = [name for name, ids in holding.items() if ids]
        # Ids this file cannot show but a new case of the unit must not use.
        view["taken_ids"] = sorted({i for name, ids in holding.items() if name != file for i in ids})
    return view


def run_test_case_show_command(args: argparse.Namespace, stdout: TextIO) -> int:
    root = Path(Project.open(args.root).root)
    file = args.file
    if not file:
        if not args.unit:
            raise CliError(text_for("cli.test_case.file_or_unit"), reason="file_or_unit_needed")
        # The unit's cases stay in one file: a run takes one.
        found, unreadable = _other_files(root)
        _all_readable(unreadable)
        holding = [n for n, cases in found if any(_posix(c.unit) == _posix(args.unit) for c in cases)]
        file = holding[0] if holding else f"tests/{unit_key(args.unit)}.tests"
    file, path = _case_path(root, file)
    stdout.write(canonical_json(_view(root, file, path, args.unit)))
    return EXIT_SUCCESS


def _json(text: str, option: str) -> list[Any]:
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        data = None
    if not isinstance(data, list):
        raise CliError(text_for("cli.test_case.must_be_a_list", option=option), reason="invalid_json_list")
    return data


def _stub(name: str, spec: Any, case_id: str) -> StubSpec | None:
    """The stub entry an edit asks for, refused when badly formed.

    Save does not read the analysis, so whether the stub and its outputs exist is left to ``generate-harness``.
    """
    if spec is None:
        return None

    def refuse(why: str) -> CliError:
        return CliError(
            text_for("cli.test_case.invalid_edit", why=f"stub '{name}' of '{case_id}' {why}"), reason="invalid_edit"
        )

    try:
        stub = parse_stub(name, spec, case_id=case_id)
    except TcmError as exc:
        raise CliError(text_for("cli.test_case.invalid_edit", why=exc.message), reason="invalid_edit") from exc
    # ASCII, as the generator takes it; fullmatch, because its ``$`` also matches before a final newline
    if not all(_IDENTIFIER.fullmatch(n) for n in (name, *stub.out_parameters, *stub.expect_args)):
        raise refuse("has a name that is not a C identifier")
    if stub.mode not in STUB_MODES:
        raise refuse(f"has unknown mode '{stub.mode}' (expected one of {', '.join(STUB_MODES)})")
    if stub.mode == "fixed" and len(stub.returns) != 1:
        raise refuse("needs exactly one return value")
    if stub.mode == "sequence" and not stub.returns:
        raise refuse("needs at least one return value")
    if stub.mode == "callback":
        if len(stub.returns) != 1 or not _IDENTIFIER.fullmatch(stub.returns[0].strip()):
            raise refuse("needs the callback's C name as its single entry")
        values: tuple[str, ...] = tuple(stub.out_parameters.values())
    else:
        values = (*stub.returns, *stub.out_parameters.values())
    # An expected argument value also goes into a C string literal, as an expected result does.
    expected = [v for given in stub.expect_args.values() for v in given if v.strip()]
    if any('"' in v or "\\" in v for v in expected):
        raise refuse("has an expected argument value with a quote or backslash")
    try:
        for value in (*values, *expected):
            _checked_value(value, f"stub '{name}' of '{case_id}' value")
    except GenError as exc:
        raise CliError(text_for("cli.test_case.invalid_edit", why=exc.message), reason="invalid_edit") from exc
    return stub


def _edit(entry: Any) -> CaseEdit:
    def refuse(why: str) -> CliError:
        return CliError(text_for("cli.test_case.invalid_edit", why=why), reason="invalid_edit")

    if not isinstance(entry, dict):
        raise refuse("each edit must be an object")
    if unknown := sorted(set(entry) - _EDIT_KEYS):
        raise refuse(f"unknown key(s) {unknown}")
    for key in _REQUIRED:
        if not isinstance(entry.get(key), str) or not entry[key].strip():
            raise refuse(f"'{key}' is required")
    maps: dict[str, dict[str, str | None]] = {}
    for key, name in _MAPS.items():
        values = entry.get(key, {})
        if not isinstance(values, dict) or not all(k and (v is None or isinstance(v, str)) for k, v in values.items()):
            raise refuse(f"'{key}' of '{entry['id']}' must map names to text or null")
        maps[name] = values
    returns, copy_of = entry.get("return"), entry.get("copy_of", "")
    if not (returns is None or isinstance(returns, str)) or not isinstance(copy_of, str):
        raise refuse(f"'return' and 'copy_of' of '{entry['id']}' must be text")
    robustness = entry.get("robustness", False)
    if not isinstance(robustness, bool):
        raise refuse(f"'robustness' of '{entry['id']}' must be true or false")
    stubs = entry.get("stubs", {})
    if not isinstance(stubs, dict):
        raise refuse(f"'stubs' of '{entry['id']}' must map dependencies to their settings or null")
    order: tuple[str, ...] | None = None
    if "call_order" in entry:
        raw = entry["call_order"]
        try:
            # [] in an edit removes the check; a file may not hold it
            order = parse_call_order(None if raw == [] else raw, case_id=entry["id"])
        except TcmError as exc:
            raise refuse(exc.message) from exc
        if not all(_IDENTIFIER.fullmatch(n) for n in order):
            raise refuse(f"'call_order' of '{entry['id']}' has a name that is not a C identifier")
    return CaseEdit(
        entry["id"], entry["unit"], entry["function"], robustness=robustness, call_order=order,
        return_value=returns, set_return="return" in entry, copy_of=copy_of,
        stubs={name: _stub(name, spec, entry["id"]) for name, spec in stubs.items()}, **maps,
    )


def run_test_case_save_command(args: argparse.Namespace, stdout: TextIO) -> int:
    root = Path(Project.open(args.root).root)
    file, path = _case_path(root, args.file)
    entries = _json(args.edits, "--edits")
    if _NOT_IN_A_VALUE.search(json.dumps(entries, ensure_ascii=False)):
        raise CliError(text_for("cli.test_case.control_character"), reason="invalid_edit")
    edits = [_edit(entry) for entry in entries]
    remove = _json(args.remove, "--remove") if args.remove else []
    if not all(isinstance(item, str) for item in remove):
        raise CliError(text_for("cli.test_case.must_be_a_list", option="--remove"), reason="invalid_json_list")
    digest, _comments, document = _read(path)
    if digest != args.digest:
        raise CliError(text_for("cli.test_case.changed", file=file), reason="test_cases_changed")
    saved = apply_edits(document, edits, remove)
    existing = {case.case_id for case in document.cases}
    new = [(_posix(e.unit), e.case_id) for e in edits if e.case_id not in existing]
    found, unreadable = _other_files(root) if new else ([], [])
    _all_readable([name for name in unreadable if name != file])
    for name, cases in found:
        used = {(_posix(c.unit), c.case_id) for c in cases} if name != file else set()
        if clash := sorted(used.intersection(new)):
            raise CliError(
                text_for("cli.test_case.duplicate_id", case=clash[0][1], file=name), reason="duplicate_case_id"
            )
    if saved != document:
        # A file that cannot be read back (a bad value path, say) is never written.
        adapter = RestrictedYamlAdapter()
        text = dump_test_cases_document(saved, keep_undigested=True)
        written = parse_test_cases_document(adapter.load(text, path=path), path=path)
        if {c.case_id: c for c in written.cases} != {c.case_id: c for c in saved.cases}:
            raise CliError(text_for("cli.test_case.not_storable"), reason="invalid_edit")
        save_test_cases_file(saved, path, discard_comments=args.discard_comments, keep_undigested=True)
    stdout.write(canonical_json(_view(root, file, path, None)))
    return EXIT_SUCCESS


HANDLERS = {
    "test-case-form": run_test_case_form_command,
    "test-case-show": run_test_case_show_command,
    "test-case-save": run_test_case_save_command,
}

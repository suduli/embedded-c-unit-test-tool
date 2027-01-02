# implements: DSN-ANA-070, DSN-ANA-040, DSN-ANA-090
"""Analysis model assembly, persistence, type graph merging, and schema versioning.

Satisfies: TOOL-PAR-100, TOOL-PAR-110, TOOL-PAR-150, DSN-ANA-070, DSN-ANA-040, DSN-ANA-090.
"""

from __future__ import annotations

import copy
import hashlib
import importlib.metadata
import json
import re
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from ectt.ana.errors import (
    AnalysisModelError,
    ExtractionError,
    FrontendParseError,
    IncompatibleSchemaVersionError,
    InvalidSchemaVersionOrderError,
    MalformedSchemaVersionError,
    MissingSchemaVersionError,
    SourceFileNotFoundError,
    TypeClosureError,
    TypeDefinitionConflictError,
)
from ectt.ana.model import (
    CALL_CLASSIFICATIONS,
    CALL_VIA,
    AnalysisModel,
    AnalysisUnit,
    DecisionInventoryModel,
    InputFileModel,
    ParsedTranslationUnit,
    ProvenanceModel,
    TypeModel,
    UnitFailureModel,
)
from ectt.core.determinism import Clock, canonical_json_bytes
from ectt.core.errors import CancellationToken
from ectt.core.fs import OutputRoot

__all__ = [
    "READER_MAJOR",
    "READER_MIN_MINOR",
    "SCHEMA_VERSION_CURRENT",
    "PER_UNIT_FAILURES",
    "assemble_analysis_model",
    "failed_unit_from_error",
    "unit_from_parsed",
    "write_analysis_model",
    "read_analysis_model",
    "load_analysis_model",
    "compute_model_digest",
]

READER_MAJOR: int = 1
READER_MIN_MINOR: int = 0
# The schema version assemble() emits for newly created models. Bumping this
# is a schema-publishing event (src/ectt/ana/schema/analysis-model-<v>.schema.json)
# and moves only this line; tests must assert this constant, never a literal,
# so a bump cannot silently strand them (root cause of the 1.0 -> 1.1 -> 1.2
# test drift fixed in TASK-001).
SCHEMA_VERSION_CURRENT: str = "1.10"
DECISION_KINDS: tuple[str, ...] = ("if", "while", "do", "for", "ternary", "expression")
_VERSION_RE = re.compile(r"^(\d+)\.(\d+)$")
# A record layout (schema 1.10). It is written into generated C, so only these forms are read.
_LAYOUT_RE = re.compile(r"custom|packed|(packed,)?aligned\([1-9][0-9]*\)|pack\((1|2|4|8|16)\)")

# Errors that describe one translation unit only (TOOL-PAR-130). Anything else is
# run-level and must propagate: catching it here would report a real defect as a
# "unit failed" record, which is the misleading output NFR-090 forbids.
PER_UNIT_FAILURES: tuple[type[Exception], ...] = (
    SourceFileNotFoundError,
    FrontendParseError,
    ExtractionError,
)


def failed_unit_from_error(
    path: Path | str,
    exc: Exception,
    *,
    diagnostics: Sequence[Any] = (),
) -> AnalysisUnit:
    """Turn one per-unit error into a failed analysis unit with a named reason.

    The caller catches ``PER_UNIT_FAILURES`` and passes the error here, so the
    other units of the run are unaffected. The message is fixed text: the raw
    exception message can embed absolute paths and libclang internals.

    Implements: TOOL-PAR-130.
    """
    if not isinstance(exc, PER_UNIT_FAILURES):
        raise TypeError(f"Only per-unit failures may become a failed unit, got {type(exc).__name__}")
    reason = str(getattr(exc, "reason", "analysis_error"))
    return AnalysisUnit(
        path=_normalize_unit_path(str(path)),
        status="failed",
        diagnostics=tuple(diagnostics),
        functions=(),
        types={},
        failure=UnitFailureModel(
            reason=reason,
            code=type(exc).__name__,
            category=str(getattr(exc, "category", "analysis")),
            message=f"unit not analysed: {reason}",
        ),
    )


def _find_all_type_refs(obj: Any) -> set[str]:
    """Recursively discover all 'ref:type.*' reference strings within a data structure."""
    refs: set[str] = set()
    if isinstance(obj, str):
        if obj.startswith("ref:"):
            refs.add(obj)
    elif isinstance(obj, Mapping):
        for v in obj.values():
            refs.update(_find_all_type_refs(v))
    elif isinstance(obj, (list, tuple, set, frozenset)):
        for item in obj:
            refs.update(_find_all_type_refs(item))
    return refs


def _normalize_unit_path(path_str: str) -> str:
    """Normalize source unit path to relative POSIX format without leading slashes or drive letters."""
    p = Path(path_str)
    # Strip drive letter if present
    if p.drive:
        path_str = path_str[len(p.drive):]
    path_str = path_str.replace("\\", "/").lstrip("/")
    parts = [part for part in path_str.split("/") if part and part != "."]
    return "/".join(parts)


def unit_from_parsed(item: ParsedTranslationUnit) -> AnalysisUnit:
    """Extract everything the model keeps from a parsed unit, so its libclang handle can be dropped.

    Implements: TOOL-PAR-130.
    """
    if item.status == "failed" or item.has_errors:
        errors = item.errors
        return AnalysisUnit(
            path=_normalize_unit_path(item.source_path),
            status="failed",
            diagnostics=item.diagnostics,
            functions=(),
            types={},
            failure=UnitFailureModel(
                reason="frontend_parse_error",
                code=FrontendParseError.__name__,
                category=FrontendParseError.category,
                message=errors[0].message if errors else "translation unit did not parse",
            ),
        )

    from ectt.ana.interface import extract_interfaces

    try:
        extracted = extract_interfaces(item)
    except ExtractionError as exc:
        return failed_unit_from_error(item.source_path, exc, diagnostics=item.diagnostics)
    return AnalysisUnit(
        path=_normalize_unit_path(extracted.path),
        status=extracted.status,
        diagnostics=extracted.diagnostics,
        functions=extracted.functions,
        types=extracted.types,
        unsupported_constructs=extracted.unsupported_constructs,
        global_variables=extracted.global_variables,
        decisions=extracted.decisions,
        decisions_complete=extracted.decisions_complete,
        external_prototypes=extracted.external_prototypes,
    )


def assemble_analysis_model(
    units: Sequence[AnalysisUnit | ParsedTranslationUnit],
    *,
    clock: Clock,
    source_root: Path | str | None = None,
    input_digests: Mapping[str, str] | None = None,
    tool_version: str | None = None,
    front_end: str | None = None,
) -> AnalysisModel:
    """Assemble individual translation unit analysis results into a unified AnalysisModel document.

    Merges per-unit type graphs into a top-level types map, enforces type closure,
    records provenance with injected clock timestamps and source input digests,
    and sets capabilities per SDD-002 §4.1.

    Implements: SDD-002 §4.1, DSN-ANA-070.
    Satisfies: TOOL-PAR-100, TOOL-PAR-110.
    """
    if clock is None:
        raise TypeError("clock is required and must implement ectt.core.determinism.Clock")

    generated_at = clock.isoformat()

    # 1. Resolve tool version and front-end identification
    if tool_version is None:
        try:
            tool_version = importlib.metadata.version("ectt")
        except importlib.metadata.PackageNotFoundError:
            # Running from an uninstalled source tree; never claim a version we cannot prove.
            tool_version = "unknown"

    if front_end is None:
        from ectt.ana.frontend import get_libclang_version_tuple

        maj, min_, patch = get_libclang_version_tuple()
        front_end = f"libclang {maj}.{min_}.{patch}"

    # 2. Process units. A per-unit failure becomes a failed unit with a named reason
    # (TOOL-PAR-130) and never removes the other units. Run-level errors (type merge,
    # closure, digests of parsed units) still propagate.
    final_units: list[AnalysisUnit] = []
    for item in units:
        if isinstance(item, ParsedTranslationUnit):
            final_units.append(unit_from_parsed(item))
        elif isinstance(item, AnalysisUnit):
            norm_path = _normalize_unit_path(item.path)
            if item.status == "failed":
                final_units.append(
                    AnalysisUnit(
                        path=norm_path,
                        status="failed",
                        diagnostics=item.diagnostics,
                        functions=(),
                        types={},
                        unsupported_constructs=item.unsupported_constructs,
                        failure=item.failure
                        or UnitFailureModel(
                            reason="unit_analysis_failed",
                            code="AnalysisError",
                            category="analysis",
                            message="unit not analysed: no reason recorded by the caller",
                        ),
                    )
                )
            else:
                final_units.append(
                    AnalysisUnit(
                        path=norm_path,
                        status=item.status,
                        diagnostics=item.diagnostics,
                        functions=item.functions,
                        types=item.types,
                        unsupported_constructs=item.unsupported_constructs,
                        global_variables=item.global_variables,
                        decisions=item.decisions,
                        decisions_complete=item.decisions_complete,
                        external_prototypes=item.external_prototypes,
                    )
                )
        else:
            raise TypeError(f"Expected AnalysisUnit or ParsedTranslationUnit, got {type(item).__name__}")

    # 3. Model-wide type merge with conflict detection (SDD-002 §4.1)
    merged_types: dict[str, TypeModel] = {}
    type_origins: dict[str, str] = {}

    for unit in final_units:
        for type_id, type_model in unit.types.items():
            if type_id not in merged_types:
                merged_types[type_id] = type_model
                type_origins[type_id] = unit.path
            else:
                existing = merged_types[type_id]
                # Compare canonical representations including source location
                if existing.to_dict() != type_model.to_dict():
                    origin_unit = type_origins[type_id]
                    raise TypeDefinitionConflictError(
                        f"Conflicting definitions for type '{type_id}' between unit '{origin_unit}' and unit '{unit.path}'",
                        type_id=type_id,
                        unit_a=origin_unit,
                        unit_b=unit.path,
                    )

    # 4. Transitive type closure validation (SDD-002 §4.2)
    # Check all ref:type.* in units and types
    units_dict_repr = [u.to_dict_without_types() for u in final_units]
    types_dict_repr = {k: v.to_dict() for k, v in merged_types.items()}
    all_refs = _find_all_type_refs(units_dict_repr) | _find_all_type_refs(types_dict_repr)

    for ref in sorted(all_refs):
        if ref.startswith("ref:"):
            target_id = ref[4:]
            if target_id not in merged_types:
                raise TypeClosureError(
                    f"Dangling type reference '{ref}': target '{target_id}' not found in model-wide types",
                    ref=ref,
                )

    # 5. Input file digests
    input_records: list[InputFileModel] = []
    base_dir = Path(source_root) if source_root is not None else None

    for unit in final_units:
        unit_path_str = unit.path
        if input_digests is not None and unit_path_str in input_digests:
            digest = input_digests[unit_path_str]
        else:
            cand = base_dir / unit_path_str if base_dir is not None else Path(unit_path_str)
            if cand.is_file():
                digest = hashlib.sha256(cand.read_bytes()).hexdigest()
            elif unit.status == "failed":
                # A failed unit may have no readable source; its failure reason records that.
                continue
            else:
                raise SourceFileNotFoundError(
                    f"Translation unit source file '{unit_path_str}' not found on disk at '{cand}'",
                    path=cand,
                )
        input_records.append(InputFileModel(path=unit_path_str, digest=digest))

    sorted_inputs = tuple(sorted(input_records, key=lambda inp: inp.path))

    provenance = ProvenanceModel(
        tool_version=tool_version,
        front_end=front_end,
        generated_at=generated_at,
        inputs=sorted_inputs,
    )

    return AnalysisModel(
        schema_version=SCHEMA_VERSION_CURRENT,
        provenance=provenance,
        units=tuple(final_units),
        types=merged_types,
        capabilities={"cfg": False},
        decision_inventory=_decision_inventory(final_units),
    )


def _decision_inventory(units: Sequence[AnalysisUnit]) -> DecisionInventoryModel:
    """The model-wide completeness of the decision inventory (TOOL-PAR-150)."""
    if not any(unit.decisions is not None for unit in units):
        return DecisionInventoryModel(status="not_extracted", detail="no unit carries a decision inventory")
    gaps = sorted(
        unit.path
        for unit in units
        if unit.status != "parsed" or unit.decisions is None or not unit.decisions_complete
    )
    if gaps:
        return DecisionInventoryModel(status="partial", detail="decisions may be missing in: " + ", ".join(gaps))
    return DecisionInventoryModel(status="complete")


def write_analysis_model(
    output_root: OutputRoot,
    rel_path: Path | str,
    model: AnalysisModel | Mapping[str, Any],
    *,
    token: CancellationToken | None = None,
) -> Path:
    """Atomically write an AnalysisModel to disk inside the confined OutputRoot.

    The write runs inside ``OutputRoot.transaction``: a cancelled or failed write leaves
    any original file byte-identical and no partial file behind (SDD-003 section 3).

    Implements: DSN-CORE-060, DSN-ANA-070.
    Satisfies: TOOL-PAR-100.
    """
    if isinstance(model, AnalysisModel):
        doc = model.to_dict()
    elif isinstance(model, Mapping):
        doc = dict(model)
    else:
        raise TypeError(f"Expected AnalysisModel or Mapping, got {type(model).__name__}")

    data = canonical_json_bytes(doc, first_keys=("schema_version",))
    # OutputRoot.transaction is re-entrant: when the caller already holds a
    # transaction scope this nested scope joins it, and the caller's scope
    # decides durability.
    with output_root.transaction(token):
        return output_root.write_bytes(rel_path, data)


def read_analysis_model(
    source: Path | str | bytes | Mapping[str, Any],
    *,
    output_root: OutputRoot | None = None,
    rel_path: Path | str | None = None,
) -> AnalysisModel:
    """Read, validate, and deserialize an AnalysisModel document.

    Enforces the SDD-002 §3 version gate, top-level key requirements,
    and SDD-002 §4.2 type closure over the merged types graph.

    Does NOT depend on libclang or jsonschema at runtime.

    Implements: SDD-002 §3, SDD-002 §4.1, SDD-002 §4.2.
    Satisfies: TOOL-PAR-100, TOOL-PAR-110.
    """
    doc: Any

    if output_root is not None and rel_path is not None:
        doc = _decode_json(_read_file(output_root.resolve_path(rel_path)))
    elif isinstance(source, Path):
        doc = _decode_json(_read_file(source))
    elif isinstance(source, str):
        # A str is JSON text if it starts with '{' after whitespace, otherwise a file path.
        if source.lstrip().startswith("{"):
            doc = _decode_json(source.encode("utf-8"))
        else:
            doc = _decode_json(_read_file(Path(source)))
    elif isinstance(source, (bytes, bytearray, memoryview)):
        doc = _decode_json(bytes(source))
    elif isinstance(source, Mapping):
        doc = dict(source)
    else:
        raise TypeError(f"Unsupported source type for read_analysis_model: {type(source).__name__}")

    if not isinstance(doc, dict):
        raise AnalysisModelError("Analysis model document root must be a JSON object", reason="invalid_root_type")

    # 1. Version gate: presence check
    if "schema_version" not in doc:
        raise MissingSchemaVersionError(
            "Missing required 'schema_version' field in analysis model document",
            reason="missing_schema_version",
        )

    # 2. Version gate: first key check (SDD-002 §3)
    keys = list(doc.keys())
    if not keys or keys[0] != "schema_version":
        first_key = keys[0] if keys else "<empty>"
        raise InvalidSchemaVersionOrderError(
            f"'schema_version' must be the first key in the analysis model document, but found '{first_key}'",
            reason="schema_version_not_first",
        )

    # 3. Version gate: format check
    raw_version = doc["schema_version"]
    if not isinstance(raw_version, str):
        raise MalformedSchemaVersionError(
            f"Expected string schema_version (e.g. '1.0'), got {type(raw_version).__name__}",
            version=raw_version,
            reason="malformed_schema_version",
        )

    match = _VERSION_RE.match(raw_version.strip())
    if not match:
        raise MalformedSchemaVersionError(
            f"Malformed schema_version '{raw_version}'; expected 'MAJOR.MINOR' format e.g. '1.0'",
            version=raw_version,
            reason="malformed_schema_version",
        )

    doc_major = int(match.group(1))
    doc_minor = int(match.group(2))

    # 4. Version gate: major incompatibility check (both directions)
    if doc_major != READER_MAJOR:
        raise IncompatibleSchemaVersionError(
            f"Incompatible schema version '{raw_version}': reader is pinned to major {READER_MAJOR} but document specifies major {doc_major}",
            reader_version=f"{READER_MAJOR}.{READER_MIN_MINOR}",
            document_version=raw_version,
            reason="major_version_mismatch",
        )

    # 5. Version gate: minor version floor check
    if doc_minor < READER_MIN_MINOR:
        raise IncompatibleSchemaVersionError(
            f"Unsupported schema version '{raw_version}': reader requires at least minor {READER_MIN_MINOR}",
            reader_version=f"{READER_MAJOR}.{READER_MIN_MINOR}",
            document_version=raw_version,
            reason="minor_version_too_low",
        )

    # 6. Required top-level keys
    required_keys = ("schema_version", "provenance", "units", "types", "capabilities")
    for rk in required_keys:
        if rk not in doc:
            raise AnalysisModelError(
                f"Missing required top-level key '{rk}' in analysis model document",
                reason="missing_required_key",
            )

    # 6b. Minor-version-gated inventories (schema 1.1: TOOL-PAR-140, TOOL-PAR-150).
    # Fail-closed per SDD-002 §3: unknown semantic values are rejected, never
    # interpreted, and a 1.1 document cannot omit either inventory.
    if doc_minor >= 1:
        if "decision_inventory" not in doc:
            raise AnalysisModelError(
                "Missing required top-level key 'decision_inventory' in analysis model document (schema >= 1.1)",
                reason="missing_decision_inventory",
            )
        inventory = doc["decision_inventory"]
        allowed_status = ("not_extracted", "partial", "complete")
        status = inventory.get("status") if isinstance(inventory, dict) else None
        if status not in allowed_status:
            raise AnalysisModelError(
                f"Unknown decision inventory status {status!r}; expected one of {allowed_status}",
                reason="unknown_decision_inventory_status",
            )
        units_obj = doc.get("units")
        if isinstance(units_obj, list):
            for idx, unit_doc in enumerate(units_obj):
                if isinstance(unit_doc, dict) and "unsupported_constructs" not in unit_doc:
                    raise AnalysisModelError(
                        f"Unit at index {idx} is missing required 'unsupported_constructs' (schema >= 1.1)",
                        reason="missing_unsupported_constructs",
                    )

    # 6c. Minor-version-gated call graph (schema 1.3: TOOL-PAR-060). Fail-closed:
    # every function must carry calls[], and every call must use a known classification
    # and via value; an unknown value is rejected, never interpreted.
    if doc_minor >= 3:
        units_for_calls = doc.get("units")
        if isinstance(units_for_calls, list):
            for u_idx, unit_doc in enumerate(units_for_calls):
                if not isinstance(unit_doc, dict):
                    continue
                for fn_doc in unit_doc.get("functions", []):
                    if not isinstance(fn_doc, dict) or "calls" not in fn_doc:
                        raise AnalysisModelError(
                            f"Function in unit at index {u_idx} is missing required 'calls' (schema >= 1.3)",
                            reason="missing_calls",
                        )
                    for call_doc in fn_doc["calls"]:
                        cls_value = call_doc.get("classification") if isinstance(call_doc, dict) else None
                        via_value = call_doc.get("via") if isinstance(call_doc, dict) else None
                        if cls_value not in CALL_CLASSIFICATIONS or via_value not in CALL_VIA:
                            raise AnalysisModelError(
                                f"Unknown call classification {cls_value!r} or via {via_value!r} (schema >= 1.3)",
                                reason="unknown_call_value",
                            )

    # 6d. Minor-version-gated failure record (schema 1.4: TOOL-PAR-130). A failed unit
    # must name its reason and carry no functions; a parsed unit must not carry one.
    if doc_minor >= 4:
        units_for_failure = doc.get("units")
        if isinstance(units_for_failure, list):
            for u_idx, unit_doc in enumerate(units_for_failure):
                if not isinstance(unit_doc, dict):
                    continue
                failure_doc = unit_doc.get("failure")
                if unit_doc.get("status") == "failed":
                    if not _is_failure_doc(failure_doc):
                        raise AnalysisModelError(
                            f"Failed unit at index {u_idx} is missing a valid 'failure' record (schema >= 1.4)",
                            reason="missing_unit_failure",
                        )
                    if unit_doc.get("functions"):
                        raise AnalysisModelError(
                            f"Failed unit at index {u_idx} must not carry functions (schema >= 1.4)",
                            reason="failed_unit_has_functions",
                        )
                elif "failure" in unit_doc:
                    raise AnalysisModelError(
                        f"Unit at index {u_idx} carries a 'failure' record but is not failed (schema >= 1.4)",
                        reason="unexpected_unit_failure",
                    )

    # 6e. Minor-version-gated schema 1.5 additions: function extent, per-
    # occurrence unsupported-construct records, and the global-variable
    # inventory (TOOL-PAR-050). Additive: every new field is optional, but a
    # present field must carry a valid value (fail-closed per SDD-002 §3);
    # an unknown value is rejected, never interpreted.
    if doc_minor >= 5:
        units_for_1_5 = doc.get("units")
        if isinstance(units_for_1_5, list):
            for u_idx, unit_doc in enumerate(units_for_1_5):
                if not isinstance(unit_doc, dict):
                    continue
                if unit_doc.get("status") == "failed" and unit_doc.get("global_variables"):
                    raise AnalysisModelError(
                        f"Failed unit at index {u_idx} must not carry global_variables (schema >= 1.5)",
                        reason="failed_unit_has_global_variables",
                    )
                functions_1_5 = unit_doc.get("functions")
                if isinstance(functions_1_5, list):
                    for fn_doc in functions_1_5:
                        if not isinstance(fn_doc, dict):
                            continue
                        start = fn_doc.get("start_line")
                        end = fn_doc.get("end_line")
                        for name, value in (("start_line", start), ("end_line", end)):
                            if value is not None and (
                                isinstance(value, bool) or not isinstance(value, int) or value < 1
                            ):
                                raise AnalysisModelError(
                                    f"Function '{fn_doc.get('name', '')}' in unit at index {u_idx} "
                                    f"carries an invalid {name} {value!r} (schema >= 1.5)",
                                    reason="invalid_function_extent",
                                )
                        if start is not None and end is not None and end < start:
                            raise AnalysisModelError(
                                f"Function '{fn_doc.get('name', '')}' in unit at index {u_idx} "
                                f"carries end_line {end} before start_line {start} (schema >= 1.5)",
                                reason="invalid_function_extent",
                            )
                constructs_1_5 = unit_doc.get("unsupported_constructs")
                if isinstance(constructs_1_5, list):
                    for uc_doc in constructs_1_5:
                        if not isinstance(uc_doc, dict):
                            continue
                        occurrences = uc_doc.get("occurrences")
                        if occurrences is None:
                            continue
                        if not isinstance(occurrences, list):
                            raise AnalysisModelError(
                                f"Unsupported construct '{uc_doc.get('kind', '')}' in unit at index {u_idx} "
                                f"carries a non-list 'occurrences' (schema >= 1.5)",
                                reason="invalid_construct_occurrence",
                            )
                        for occ_doc in occurrences:
                            if (
                                not isinstance(occ_doc, dict)
                                or not isinstance(occ_doc.get("function"), str)
                                or not occ_doc.get("function")
                            ):
                                raise AnalysisModelError(
                                    f"Unsupported construct '{uc_doc.get('kind', '')}' in unit at index {u_idx} "
                                    f"carries an occurrence without a named owner function (schema >= 1.5)",
                                    reason="invalid_construct_occurrence",
                                )
                        count = uc_doc.get("count")
                        if occurrences and isinstance(count, int) and not isinstance(count, bool) and count != len(occurrences):
                            raise AnalysisModelError(
                                f"Unsupported construct '{uc_doc.get('kind', '')}' in unit at index {u_idx} "
                                f"records count {count} but carries {len(occurrences)} occurrences (schema >= 1.5)",
                                reason="occurrence_count_mismatch",
                            )
                globals_1_5 = unit_doc.get("global_variables")
                if globals_1_5 is not None:
                    if not isinstance(globals_1_5, list):
                        raise AnalysisModelError(
                            f"Unit at index {u_idx} carries a non-list 'global_variables' (schema >= 1.5)",
                            reason="invalid_global_variables",
                        )
                    for gv_doc in globals_1_5:
                        if (
                            not isinstance(gv_doc, dict)
                            or not isinstance(gv_doc.get("name"), str)
                            or not gv_doc.get("name")
                            or not isinstance(gv_doc.get("type"), str)
                            or not isinstance(gv_doc.get("has_initializer"), bool)
                            or gv_doc.get("storage_class") not in ("none", "static", "extern")
                        ):
                            raise AnalysisModelError(
                                f"Unit at index {u_idx} carries an invalid global_variables record (schema >= 1.5)",
                                reason="invalid_global_variable_record",
                            )

    # 6f. Minor-version-gated decision inventory (schema 1.6). Fail-closed: a
    # present record must name a known kind and carry well-formed conditions.
    if doc_minor >= 6 and isinstance(doc.get("units"), list):
        for u_idx, unit_doc in enumerate(doc["units"]):
            if not isinstance(unit_doc, dict) or "decisions" not in unit_doc:
                continue
            records = unit_doc["decisions"]
            if not isinstance(records, list) or not all(_is_decision_doc(r) for r in records):
                raise AnalysisModelError(
                    f"Unit at index {u_idx} carries an invalid decision record (schema >= 1.6)",
                    reason="invalid_decision_record",
                )

    # 6g. Minor-version-gated declaration qualifiers (schema 1.7). Fail-closed:
    # a present qualifier field must be a boolean; anything else is refused,
    # never interpreted.
    if doc_minor >= 7 and isinstance(doc.get("units"), list):
        for u_idx, unit_doc in enumerate(doc["units"]):
            if not isinstance(unit_doc, dict):
                continue
            variables = unit_doc.get("global_variables", [])
            if isinstance(variables, list):
                for v_idx, var_doc in enumerate(variables):
                    if not isinstance(var_doc, dict):
                        continue
                    for field in ("is_const", "is_volatile"):
                        value = var_doc.get(field)
                        if value is not None and not isinstance(value, bool):
                            raise AnalysisModelError(
                                f"Unit at index {u_idx} global at index {v_idx} "
                                f"carries a non-boolean '{field}' (schema >= 1.7)",
                                reason="invalid_qualifier_field",
                            )
            functions = unit_doc.get("functions", [])
            if isinstance(functions, list):
                for f_idx, fn_doc in enumerate(functions):
                    if not isinstance(fn_doc, dict):
                        continue
                    params = fn_doc.get("parameters", [])
                    if not isinstance(params, list):
                        continue
                    for p_idx, param_doc in enumerate(params):
                        if not isinstance(param_doc, dict):
                            continue
                        for field in ("is_const", "is_volatile"):
                            value = param_doc.get(field)
                            if value is not None and not isinstance(value, bool):
                                raise AnalysisModelError(
                                    f"Unit at index {u_idx} function at index {f_idx} "
                                    f"parameter at index {p_idx} carries a non-boolean "
                                    f"'{field}' (schema >= 1.7)",
                                    reason="invalid_qualifier_field",
                                )

    # 6h. Minor-version-gated complexity (schema 1.8). Fail-closed: a present
    # value must be a positive integer.
    if doc_minor >= 8 and isinstance(doc.get("units"), list):
        for u_idx, unit_doc in enumerate(doc["units"]):
            functions = unit_doc.get("functions", []) if isinstance(unit_doc, dict) else []
            for fn_doc in functions if isinstance(functions, list) else []:
                if not isinstance(fn_doc, dict) or "complexity" not in fn_doc:
                    continue
                value = fn_doc["complexity"]
                if type(value) is not int or value < 1:
                    raise AnalysisModelError(
                        f"Unit at index {u_idx} carries an invalid complexity (schema >= 1.8)",
                        reason="invalid_complexity_field",
                    )

    # 7. Type closure validation over merged map on read (SDD-002 §4.2)
    types_obj = doc["types"]
    if not isinstance(types_obj, dict):
        raise AnalysisModelError("Expected 'types' to be an object mapping type IDs to definitions", reason="invalid_types")

    units_obj = doc["units"]
    if not isinstance(units_obj, list):
        raise AnalysisModelError("Expected 'units' to be an array of translation unit objects", reason="invalid_units")

    for type_id, entry in types_obj.items() if isinstance(types_obj, dict) else ():
        layout = entry.get("layout") if isinstance(entry, dict) else None
        if layout is not None and not (isinstance(layout, str) and _LAYOUT_RE.fullmatch(layout)):
            raise AnalysisModelError(f"Type '{type_id}' carries an invalid layout", reason="invalid_record_layout")

    all_refs = _find_all_type_refs(units_obj) | _find_all_type_refs(types_obj)
    for ref in sorted(all_refs):
        if ref.startswith("ref:"):
            target_id = ref[4:]
            if target_id not in types_obj:
                raise TypeClosureError(
                    f"Dangling type reference '{ref}': target '{target_id}' not found in model-wide types",
                    ref=ref,
                )

    # 8. Reconstruct typed model, ignoring unknown fields per SDD-002 §3 minor bump rule
    return AnalysisModel.from_dict(doc)


# Canonical alias for reader
load_analysis_model = read_analysis_model


def _is_decision_doc(value: Any) -> bool:
    """True when a decision record is well formed (schema 1.6)."""

    def is_line(item: Any) -> bool:
        return isinstance(item, int) and not isinstance(item, bool) and item >= 1

    return (
        isinstance(value, dict)
        and value.get("kind") in DECISION_KINDS
        and isinstance(value.get("function"), str)
        and isinstance(value.get("expression"), str)
        and all(is_line(value.get(key)) for key in ("line", "column", "start_line", "end_line"))
        and isinstance(value.get("conditions"), list)
        and bool(value["conditions"])
        and all(
            isinstance(c, dict)
            and is_line(c.get("line"))
            and is_line(c.get("column"))
            and isinstance(c.get("expression"), str)
            for c in value["conditions"]
        )
    )


def _is_failure_doc(value: Any) -> bool:
    """True when a failure record carries all four string fields (schema 1.4)."""
    return isinstance(value, dict) and all(
        isinstance(value.get(key), str) for key in ("reason", "code", "category", "message")
    )


def _read_file(path: Path) -> bytes:
    try:
        return path.read_bytes()
    except OSError as exc:
        raise AnalysisModelError(
            f"Failed to read analysis model file '{path}': {exc}",
            reason="model_read_error",
        ) from exc


def _decode_json(data: bytes) -> Any:
    try:
        return json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise AnalysisModelError(
            f"Analysis model is not valid UTF-8 JSON: {exc}",
            reason="invalid_json",
        ) from exc


def compute_model_digest(model: AnalysisModel | Mapping[str, Any]) -> str:
    """Compute deterministic content digest of an analysis model excluding provenance.generated_at.

    Implements: SDD-003 §9 content-addressed cache and TOOL-HAR-110 staleness checks.
    """
    if isinstance(model, AnalysisModel):
        return model.content_digest()
    doc_copy = copy.deepcopy(dict(model))
    if "provenance" in doc_copy and isinstance(doc_copy["provenance"], dict):
        doc_copy["provenance"].pop("generated_at", None)
    return hashlib.sha256(canonical_json_bytes(doc_copy)).hexdigest()

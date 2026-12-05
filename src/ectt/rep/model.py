# implements: TOOL-REP-070, TOOL-REP-090, TOOL-REP-100, TOOL-REP-130
"""Single intermediate report model (WP-REP-01, WP-REP-06).

One documented intermediate data model feeds every report format: renderers
consume only the model's accessors, so two renderers cannot disagree on a
test status or a coverage figure (TOOL-REP-090), and rendering is a pure
function of the model content (TOOL-REP-100; the report-creation timestamp
is excluded from rendered output).

Provenance (WP-REP-06, TOOL-REP-070): the model embeds the core provenance
record — tool version, build id, interpreter version, dependency and schema
versions, input digests, and the execution timestamp — plus the execution
facts (where, toolchain, target). The provenance record carries its own
content digest, verified on load; the wall-clock timestamps are never hashed.

Format versioning (WP-REP-06, TOOL-REP-130): the format is versioned and its
changes are documented in ``FORMAT_CHANGELOG``. The reader accepts every
version in ``SUPPORTED_FORMAT_VERSIONS``; the writer emits
``REPORT_MODEL_SCHEMA_VERSION``.

Identity follows decision D-02 ("stable ids plus content digests"): every
executed test entry carries the content digest of the test definition it
executed, and the model carries a report id computed over its canonical
content and verified on load.

Satisfies: TOOL-REP-070, TOOL-REP-090, TOOL-REP-100, TOOL-REP-130.
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from typing import Any

from ectt.core.determinism import Clock, canonical_json, canonical_json_bytes, stable_id
from ectt.core.provenance import ProvenanceRecord, build_provenance
from ectt.exh.results import ResultSet, dump_result_set
from ectt.rep.errors import ReportModelError
from ectt.rep.output_text import refuse_unencodable

__all__ = [
    "FORMAT_CHANGELOG",
    "REPORT_MODEL_SCHEMA_VERSION",
    "SUPPORTED_FORMAT_VERSIONS",
    "TEST_STATUSES",
    "CoverageEntry",
    "ExecutionFacts",
    "ReportModel",
    "TestEntry",
    "build_report_model",
    "coverage_entry",
    "dump_report_model",
    "load_report_model",
    "report_model_to_dict",
    "test_entry",
]

#: Versioned format history (TOOL-REP-130): changes to the report model
#: format are documented here so archived reports stay interpretable.
FORMAT_CHANGELOG: tuple[tuple[str, str], ...] = (
    (
        "1.0",
        "Initial report model: run id, tests, coverage, partial flag, "
        "generated_at, report id.",
    ),
    (
        "1.1",
        "Added execution facts (where, toolchain, target) and an embedded "
        "provenance record with its own content digest (TOOL-REP-070). The "
        "reader still accepts 1.0 documents.",
    ),
)

#: Versions the reader accepts (TOOL-REP-130: archived reports stay readable).
SUPPORTED_FORMAT_VERSIONS: tuple[str, ...] = ("1.0", "1.1")

#: Version the writer emits.
REPORT_MODEL_SCHEMA_VERSION = "1.1"

#: The report status vocabulary: the S3 outcome vocabulary of the execution
#: host (ectt.exh.results), carried unchanged.
TEST_STATUSES = ("pass", "fail", "error", "timeout", "not_run")


@dataclass(frozen=True)
class TestEntry:
    """One test's status in the report model."""

    test_id: str
    status: str
    digest: str = ""  # content digest of the executed definition; empty only for not_run

    def to_dict(self) -> dict[str, Any]:
        """Return the canonical dictionary form."""
        return {"digest": self.digest, "status": self.status, "test_id": self.test_id}


@dataclass(frozen=True)
class CoverageEntry:
    """One unit's coverage figures in the report model.

    Figures are the raw counters; derived ratios are a display concern and
    are deliberately not part of the model (REP-10 export is WP-REP-06/P4).
    """

    unit: str
    covered: int
    total: int

    def to_dict(self) -> dict[str, Any]:
        """Return the canonical dictionary form."""
        return {"covered": self.covered, "total": self.total, "unit": self.unit}


@dataclass(frozen=True)
class ModifiedCopy:
    """A file tested as a modified copy, not as delivered (B2).

    Recorded when a wrapped build compiled a copy of a source file in which the
    keywords of static functions were removed so the wrap could replace them.
    Plain data only: the producer is ectt.gen.callwrap, which the report model
    does not import. ``functions`` is ordered (name, removed keywords).
    """

    copy_name: str
    original_path: str
    functions: tuple[tuple[str, tuple[str, ...]], ...]

    def __post_init__(self) -> None:
        _id(self.copy_name, "modified copy name")
        _non_empty(self.original_path, "modified copy original path")
        if not self.functions:
            raise ReportModelError("a modified copy names no functions", reason="invalid_modified_copy")
        names = [name for name, _ in self.functions]
        if len(set(names)) != len(names):
            raise ReportModelError("a modified copy repeats a function", reason="invalid_modified_copy")
        for name, removed in self.functions:
            _id(name, "modified copy function")
            if not removed or any(not _id_ok(word) for word in removed):
                raise ReportModelError(
                    f"function '{name}' in a modified copy has no valid removed keyword",
                    reason="invalid_modified_copy",
                )
        # Keyword order is not meaningful; store it sorted so equal copies compare equal.
        object.__setattr__(
            self,
            "functions",
            tuple((name, tuple(sorted(removed))) for name, removed in self.functions),
        )

    def to_dict(self) -> dict[str, Any]:
        """Return the canonical dictionary form."""
        return {
            "copy_name": self.copy_name,
            "functions": [{"name": name, "removed": sorted(removed)} for name, removed in self.functions],
            "original_path": self.original_path,
        }


def _id_ok(value: Any) -> bool:
    return isinstance(value, str) and bool(value) and not any(char.isspace() for char in value)


@dataclass(frozen=True)
class ExecutionFacts:
    """Where and on what a run executed (TOOL-REP-070)."""

    where: str
    toolchain: str
    target_id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        """Return the canonical dictionary form."""
        return {"target_id": self.target_id, "toolchain": self.toolchain, "where": self.where}


@dataclass(frozen=True)
class ReportModel:
    """The single intermediate report model every format renders from."""

    report_id: str
    run_id: str
    tests: tuple[TestEntry, ...]
    coverage: tuple[CoverageEntry, ...]
    partial: bool
    generated_at: str
    execution: ExecutionFacts | None = None
    provenance: ProvenanceRecord | None = None
    modified_copies: tuple[ModifiedCopy, ...] = ()

    def test_statuses(self) -> dict[str, str]:
        """Return the test statuses; the one source every renderer consumes."""
        return {entry.test_id: entry.status for entry in self.tests}

    def coverage_figures(self) -> dict[str, tuple[int, int]]:
        """Return the coverage figures; the one source every renderer consumes."""
        return {entry.unit: (entry.covered, entry.total) for entry in self.coverage}

    def provenance_facts(self) -> dict[str, str]:
        """The four facts TOOL-REP-070 names, as every renderer records them.

        Empty for a 1.0 document loaded without provenance. ``target`` reads
        ``none`` when the run recorded no target id.
        """
        if self.provenance is None or self.execution is None:
            return {}
        generated = self.provenance.generated_at or "unknown"
        return {
            "compiler": self.execution.toolchain,
            "executed_at": generated,
            "target": self.execution.target_id or "none",
            "tool_version": self.provenance.tool_version,
        }


def _id(value: Any, what: str) -> str:
    if not isinstance(value, str) or not value or any(char.isspace() for char in value):
        raise ReportModelError(f"{what} must be a non-empty string without whitespace", reason="invalid_id")
    # A lone surrogate would surface later as a bare UnicodeEncodeError from
    # the digest computation; refused here, by name, before anything digests.
    refuse_unencodable(value, what)
    return value


def _non_empty(value: Any, what: str) -> str:
    if not isinstance(value, str) or not value:
        raise ReportModelError(f"{what} must be a non-empty string", reason="invalid_field")
    return value


def test_entry(test_id: str, status: str, digest: str = "") -> TestEntry:
    """Construct a validated test entry."""
    _id(test_id, "test id")
    if status not in TEST_STATUSES:
        raise ReportModelError(
            f"test '{test_id}' has unknown status '{status}' (vocabulary: {', '.join(TEST_STATUSES)})",
            reason="invalid_status",
        )
    if not isinstance(digest, str):
        raise ReportModelError(f"test '{test_id}' digest must be a string", reason="invalid_digest")
    refuse_unencodable(digest, f"test '{test_id}' digest")
    if status != "not_run" and not digest:
        raise ReportModelError(
            f"executed test '{test_id}' requires the digest of the definition it ran (D-02)",
            reason="missing_digest",
        )
    return TestEntry(test_id=test_id, status=status, digest=digest)


def coverage_entry(unit: str, covered: int, total: int) -> CoverageEntry:
    """Construct a validated coverage entry."""
    _id(unit, "coverage unit id")
    if not isinstance(covered, int) or not isinstance(total, int) or isinstance(covered, bool) or isinstance(total, bool):
        raise ReportModelError(f"coverage figures for '{unit}' must be integers", reason="invalid_coverage_figures")
    if covered < 0 or total < 0 or covered > total:
        raise ReportModelError(
            f"coverage figures for '{unit}' are inconsistent: covered={covered}, total={total}",
            reason="invalid_coverage_figures",
        )
    return CoverageEntry(unit=unit, covered=covered, total=total)


def _execution_facts(result_set: ResultSet) -> ExecutionFacts:
    where = _non_empty(result_set.execution.where, "execution where")
    toolchain = _non_empty(result_set.execution.toolchain, "execution toolchain")
    target_id = result_set.execution.target_id
    if target_id is not None:
        _id(target_id, "target id")
    return ExecutionFacts(where=where, toolchain=toolchain, target_id=target_id)


def make_report_model(
    *,
    run_id: str,
    tests: tuple[TestEntry, ...],
    coverage: tuple[CoverageEntry, ...],
    partial: bool,
    generated_at: str,
    execution: ExecutionFacts | None,
    provenance: ProvenanceRecord | None,
    modified_copies: tuple[ModifiedCopy, ...] = (),
) -> ReportModel:
    """Build a digest-bound model outside a ``ResultSet`` (e.g. a CI merge).

    ``execution`` may be ``None`` when no single runner produced the report.
    """
    body: dict[str, Any] = {
        "coverage": [entry.to_dict() for entry in coverage],
        "generated_at": generated_at,
        "partial": partial,
        "run_id": run_id,
        "tests": [entry.to_dict() for entry in tests],
    }
    if execution is not None:
        body["execution"] = execution.to_dict()
    if provenance is not None:
        body["provenance"] = provenance.to_dict()
    if modified_copies:
        body["modified_copies"] = [copy.to_dict() for copy in modified_copies]
    report_id = stable_id(canonical_json_bytes(body))
    return ReportModel(
        report_id=report_id,
        run_id=run_id,
        tests=tests,
        coverage=coverage,
        partial=partial,
        generated_at=generated_at,
        execution=execution,
        provenance=provenance,
        modified_copies=modified_copies,
    )


def build_report_model(
    result_set: ResultSet,
    *,
    coverage: Iterable[CoverageEntry] = (),
    clock: Clock,
    python_version: str | None = None,
    build_id: str | None = None,
) -> ReportModel:
    """Aggregate one run's results and optional coverage figures into the model.

    Embeds the execution facts and the core provenance record (TOOL-REP-070):
    tool version, build id, interpreter version, schema versions, and the
    digest of the result set the report was built from. Tests not executed
    (``result_set.not_executed``) enter with status ``not_run`` and no digest.
    Timestamps enter only through the injected Clock (TOOL-REP-100).

    ``python_version`` and ``build_id`` replace the running environment's values
    in the provenance. Only for documents that must not vary between machines,
    such as published examples.
    """
    if not isinstance(result_set, ResultSet):
        raise TypeError(f"Expected ectt.exh.results.ResultSet, got {type(result_set).__name__}")
    _id(result_set.run_id, "run id")

    entries: dict[str, TestEntry] = {}
    for record in result_set.results:
        if record.test_id in entries:
            raise ReportModelError(f"duplicate result for test '{record.test_id}'", reason="duplicate_test")
        entries[record.test_id] = test_entry(record.test_id, record.outcome, record.test_digest)
    for test_id in result_set.not_executed:
        if test_id in entries:
            raise ReportModelError(
                f"test '{test_id}' has both a result and a not-executed entry",
                reason="conflicting_test_state",
            )
        entries[test_id] = test_entry(test_id, "not_run", "")

    coverage_map: dict[str, CoverageEntry] = {}
    for entry in coverage:
        if entry.unit in coverage_map:
            raise ReportModelError(f"duplicate coverage entry for unit '{entry.unit}'", reason="duplicate_coverage")
        # A bare CoverageEntry skips coverage_entry's checks by design; a lone
        # surrogate is still refused here, because the report id digests the
        # unit and would otherwise raise a bare UnicodeEncodeError.
        refuse_unencodable(entry.unit, "coverage unit id")
        coverage_map[entry.unit] = entry

    execution = _execution_facts(result_set)
    provenance = build_provenance(
        clock=clock,
        schema_versions={
            "report_model": REPORT_MODEL_SCHEMA_VERSION,
            "result_set": result_set.schema_version,
        },
        input_digests={"result_set": stable_id(dump_result_set(result_set))},
    )
    if python_version is not None:
        provenance = replace(provenance, python_version=python_version)
    if build_id is not None:
        provenance = replace(provenance, build_id=build_id)

    return make_report_model(
        run_id=result_set.run_id,
        tests=tuple(entries[key] for key in sorted(entries)),
        coverage=tuple(coverage_map[key] for key in sorted(coverage_map)),
        partial=result_set.partial,
        generated_at=clock.isoformat(),
        execution=execution,
        provenance=provenance,
    )


def report_model_to_dict(model: ReportModel) -> dict[str, Any]:
    """Return the canonical dictionary form (schema_version first on dump)."""
    doc: dict[str, Any] = {
        "coverage": [entry.to_dict() for entry in model.coverage],
        "generated_at": model.generated_at,
        "partial": model.partial,
        "report_id": model.report_id,
        "run_id": model.run_id,
        "schema_version": REPORT_MODEL_SCHEMA_VERSION,
        "tests": [entry.to_dict() for entry in model.tests],
    }
    if model.execution is not None:
        doc["execution"] = model.execution.to_dict()
    if model.provenance is not None:
        doc["provenance"] = model.provenance.to_dict()
    if model.modified_copies:
        doc["modified_copies"] = [copy.to_dict() for copy in model.modified_copies]
    return doc


def dump_report_model(model: ReportModel) -> str:
    """Serialise the model to byte-deterministic canonical JSON text."""
    return canonical_json(report_model_to_dict(model), first_keys=("schema_version",))


def _field(data: Mapping[str, Any], key: str, where: str) -> Any:
    if key not in data:
        raise ReportModelError(f"report model {where} is missing required field '{key}'", reason="missing_field")
    return data[key]


def _provenance_from_dict(data: Mapping[str, Any]) -> ProvenanceRecord:
    """Rebuild and digest-verify an embedded provenance record."""
    for key in ("tool_version", "build_id", "python_version", "dependencies", "schema_versions", "input_digests", "digest"):
        _field(data, key, "provenance record")
    record = ProvenanceRecord(
        tool_version=_non_empty(data["tool_version"], "provenance tool_version"),
        build_id=_non_empty(data["build_id"], "provenance build_id"),
        python_version=_non_empty(data["python_version"], "provenance python_version"),
        dependencies=dict(data["dependencies"]),
        schema_versions=dict(data["schema_versions"]),
        input_digests=dict(data["input_digests"]),
        generated_at=data.get("generated_at"),
    )
    if record.digest != data["digest"]:
        raise ReportModelError(
            "embedded provenance digest does not match its content",
            reason="digest_mismatch",
        )
    return record


def _execution_from_dict(data: Mapping[str, Any]) -> ExecutionFacts:
    where = _non_empty(_field(data, "where", "execution facts"), "execution where")
    toolchain = _non_empty(_field(data, "toolchain", "execution facts"), "execution toolchain")
    target_id = data.get("target_id")
    if target_id is not None:
        _id(target_id, "target id")
    return ExecutionFacts(where=where, toolchain=toolchain, target_id=target_id)


def _modified_copies_from(doc: Mapping[str, Any]) -> tuple[ModifiedCopy, ...]:
    """The optional 'modified_copies' list; absent means none (older reports)."""
    if "modified_copies" not in doc:
        return ()
    raw_copies = doc["modified_copies"]
    if not isinstance(raw_copies, list) or not raw_copies:
        raise ReportModelError("'modified_copies' must be a non-empty array when present", reason="invalid_modified_copy")
    copies: list[ModifiedCopy] = []
    for raw in raw_copies:
        if not isinstance(raw, Mapping):
            raise ReportModelError("every modified copy must be an object", reason="invalid_modified_copy")
        raw_functions = _field(raw, "functions", "modified copy")
        if not isinstance(raw_functions, list):
            raise ReportModelError("'functions' must be an array", reason="invalid_modified_copy")
        functions: list[tuple[str, tuple[str, ...]]] = []
        for item in raw_functions:
            if not isinstance(item, Mapping):
                raise ReportModelError("every modified copy function must be an object", reason="invalid_modified_copy")
            removed = _field(item, "removed", "modified copy function")
            if not isinstance(removed, list) or not all(isinstance(word, str) for word in removed):
                raise ReportModelError("'removed' must be an array of keywords", reason="invalid_modified_copy")
            functions.append((_field(item, "name", "modified copy function"), tuple(removed)))
        copies.append(
            ModifiedCopy(
                copy_name=_field(raw, "copy_name", "modified copy"),
                original_path=_field(raw, "original_path", "modified copy"),
                functions=tuple(functions),
            )
        )
    return tuple(copies)


def load_report_model(source: str | bytes | Mapping[str, Any]) -> ReportModel:
    """Load and validate a persisted report model.

    Accepts every version in ``SUPPORTED_FORMAT_VERSIONS`` (TOOL-REP-130);
    refuses unknown versions and documents whose stored report id does not
    match the id recomputed from the content (D-02 digest binding).
    """
    if isinstance(source, (bytes, bytearray, memoryview)):
        doc: Any = json.loads(bytes(source).decode("utf-8"))
    elif isinstance(source, str):
        doc = json.loads(source)
    elif isinstance(source, Mapping):
        doc = dict(source)
    else:
        raise TypeError(f"Unsupported report model source: {type(source).__name__}")
    if not isinstance(doc, Mapping):
        raise ReportModelError("report model document root must be a JSON object", reason="invalid_root_type")

    version = _field(doc, "schema_version", "document")
    if version not in SUPPORTED_FORMAT_VERSIONS:
        raise ReportModelError(
            f"unsupported report model schema version '{version}' "
            f"(reader accepts: {', '.join(SUPPORTED_FORMAT_VERSIONS)})",
            reason="incompatible_schema_version",
        )

    run_id = _field(doc, "run_id", "document")
    generated_at = _field(doc, "generated_at", "document")
    partial = _field(doc, "partial", "document")
    stored_report_id = _field(doc, "report_id", "document")
    if not isinstance(partial, bool):
        raise ReportModelError("'partial' must be a boolean", reason="invalid_partial")
    _id(run_id, "run id")
    _non_empty(generated_at, "generated_at")

    raw_tests = _field(doc, "tests", "document")
    raw_coverage = _field(doc, "coverage", "document")
    if not isinstance(raw_tests, list) or not isinstance(raw_coverage, list):
        raise ReportModelError("'tests' and 'coverage' must be arrays", reason="invalid_collection")

    tests: list[TestEntry] = []
    seen_tests: set[str] = set()
    for raw in raw_tests:
        if not isinstance(raw, Mapping):
            raise ReportModelError("every test entry must be an object", reason="invalid_entry")
        entry = test_entry(_field(raw, "test_id", "test entry"), _field(raw, "status", "test entry"), raw.get("digest", ""))
        if entry.test_id in seen_tests:
            raise ReportModelError(f"duplicate test entry '{entry.test_id}'", reason="duplicate_test")
        seen_tests.add(entry.test_id)
        tests.append(entry)

    coverage_list: list[CoverageEntry] = []
    seen_units: set[str] = set()
    for raw in raw_coverage:
        if not isinstance(raw, Mapping):
            raise ReportModelError("every coverage entry must be an object", reason="invalid_entry")
        cov_entry = coverage_entry(_field(raw, "unit", "coverage entry"), _field(raw, "covered", "coverage entry"), _field(raw, "total", "coverage entry"))
        if cov_entry.unit in seen_units:
            raise ReportModelError(f"duplicate coverage entry '{cov_entry.unit}'", reason="duplicate_coverage")
        seen_units.add(cov_entry.unit)
        coverage_list.append(cov_entry)

    execution: ExecutionFacts | None = None
    provenance: ProvenanceRecord | None = None
    if version == "1.0":
        for extra in ("execution", "provenance"):
            if extra in doc:
                raise ReportModelError(
                    f"schema version 1.0 does not carry '{extra}'",
                    reason="unexpected_field",
                )
    else:
        # Merged reports have no single runner, so 'execution' is optional;
        # provenance stays mandatory for every 1.1+ document.
        if "execution" in doc:
            execution = _execution_from_dict(doc["execution"])
        provenance = _provenance_from_dict(_field(doc, "provenance", "document"))

    modified_copies = _modified_copies_from(doc)
    body: dict[str, Any] = {
        "coverage": [entry.to_dict() for entry in coverage_list],
        "generated_at": generated_at,
        "partial": partial,
        "run_id": run_id,
        "tests": [entry.to_dict() for entry in tests],
    }
    if execution is not None:
        body["execution"] = execution.to_dict()
    if provenance is not None:
        body["provenance"] = provenance.to_dict()
    if modified_copies:
        body["modified_copies"] = [copy.to_dict() for copy in modified_copies]
    recomputed = stable_id(canonical_json_bytes(body))
    if recomputed != stored_report_id:
        raise ReportModelError(
            "stored report id does not match the recomputed content digest",
            reason="digest_mismatch",
        )

    return ReportModel(
        report_id=stored_report_id,
        run_id=run_id,
        tests=tuple(tests),
        coverage=tuple(coverage_list),
        partial=partial,
        generated_at=generated_at,
        execution=execution,
        provenance=provenance,
        modified_copies=modified_copies,
    )

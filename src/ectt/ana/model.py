# implements: DSN-ANA-090, DSN-ANA-020
"""Data model for translation units, function interfaces, and type graphs.

Satisfies: TOOL-PAR-010, TOOL-PAR-020, TOOL-PAR-030, TOOL-PAR-040, TOOL-PAR-050, TOOL-PAR-140, TOOL-PAR-150, TOOL-PAR-160, DSN-ANA-090, DSN-ANA-020, DSN-ANA-100, DSN-ANA-110, DSN-ANA-120.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from typing import Any

from ectt.core.determinism import canonical_json, canonical_json_bytes

__all__ = [
    "Diagnostic",
    "ParsedTranslationUnit",
    "ParseResult",
    "SourceLocation",
    "RangeModel",
    "DimensionModel",
    "ParameterModel",
    "GlobalAccessModel",
    "FunctionModel",
    "StructMemberModel",
    "EnumeratorModel",
    "TypeModel",
    "UnsupportedConstructModel",
    "ConstructOccurrenceModel",
    "GlobalVariableModel",
    "ConditionModel",
    "DecisionInventoryModel",
    "DecisionModel",
    "UnitFailureModel",
    "AnalysisUnit",
    "InputFileModel",
    "ProvenanceModel",
    "AnalysisModel",
]


@dataclass(frozen=True)
class RangeModel:
    """Optional value-range constraint on a parameter, field, or type (TOOL-PAR-160).

    Bounds are strings because ranges may span integers, enumeration names, or
    character literals; their semantics belong to the consumer (bounded
    generation). The analyzer never manufactures ranges from C source — they
    are authored data the model round-trips losslessly.
    """

    low: str | None = None
    high: str | None = None
    detail: str | None = None

    def to_dict(self) -> dict[str, Any]:
        """Return dictionary representation; absent bounds are omitted."""
        res: dict[str, Any] = {}
        if self.low is not None:
            res["low"] = self.low
        if self.high is not None:
            res["high"] = self.high
        if self.detail is not None:
            res["detail"] = self.detail
        return res

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> RangeModel:
        """Create RangeModel from dictionary representation."""
        if not isinstance(data, dict):
            data = {}
        return cls(low=data.get("low"), high=data.get("high"), detail=data.get("detail"))


@dataclass(frozen=True)
class DimensionModel:
    """Optional array dimension metadata (TOOL-PAR-160).

    ``size`` mirrors the outer bound when numeric; ``low``/``high`` are
    authored size bounds and ``index_type`` a ``ref:type.<id>`` reference for
    bounded generation. Nested array element chains remain the primary shape
    encoding; dimensions add authored generation metadata.
    """

    size: int | None = None
    low: str | None = None
    high: str | None = None
    index_type: str | None = None

    def to_dict(self) -> dict[str, Any]:
        """Return dictionary representation; absent fields are omitted."""
        res: dict[str, Any] = {}
        if self.size is not None:
            res["size"] = self.size
        if self.low is not None:
            res["low"] = self.low
        if self.high is not None:
            res["high"] = self.high
        if self.index_type is not None:
            res["index_type"] = self.index_type
        return res

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> DimensionModel:
        """Create DimensionModel from dictionary representation."""
        if not isinstance(data, dict):
            data = {}
        return cls(
            size=data.get("size"),
            low=data.get("low"),
            high=data.get("high"),
            index_type=data.get("index_type"),
        )


@dataclass(frozen=True)
class Diagnostic:
    """Normalized diagnostic produced during translation unit parsing.

    Attributes:
        message: Human-readable diagnostic message text.
        severity: Severity string ('ignored', 'note', 'warning', 'error', 'fatal').
        severity_code: Raw libclang diagnostic severity integer (0=Ignored, 1=Note, 2=Warning, 3=Error, 4=Fatal).
        file: Normalized source file path where diagnostic occurred (if known).
        line: 1-indexed source line number (if known).
        column: 1-indexed source column number (if known).
        category: Optional diagnostic category name.
    """

    message: str
    severity: str
    severity_code: int = 0
    file: str | None = None
    line: int | None = None
    column: int | None = None
    category: str | None = None

    @property
    def is_error(self) -> bool:
        """Return True if this diagnostic is an error or fatal error."""
        return self.severity in ("error", "fatal") or self.severity_code >= 3

    def to_dict(self) -> dict[str, Any]:
        """Return plain dictionary representation."""
        result: dict[str, Any] = {
            "message": self.message,
            "severity": self.severity,
            "severity_code": self.severity_code,
        }
        if self.file is not None:
            result["file"] = self.file
        if self.line is not None:
            result["line"] = self.line
        if self.column is not None:
            result["column"] = self.column
        if self.category is not None:
            result["category"] = self.category
        return result

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Diagnostic:
        """Create Diagnostic from dictionary representation."""
        return cls(
            message=data.get("message", ""),
            severity=data.get("severity", "ignored"),
            severity_code=int(data.get("severity_code", 0)),
            file=data.get("file"),
            line=data.get("line"),
            column=data.get("column"),
            category=data.get("category"),
        )

    def __str__(self) -> str:
        """Formatted string representation."""
        loc = ""
        if self.file is not None:
            loc = self.file
            if self.line is not None:
                loc += f":{self.line}"
                if self.column is not None:
                    loc += f":{self.column}"
            loc += ": "
        return f"{loc}{self.severity}: {self.message}"


@dataclass(frozen=True)
class ParsedTranslationUnit:
    """In-memory result of parsing a translation unit with the C front-end.

    Implements: DSN-ANA-090.

    Attributes:
        source_path: POSIX-normalized relative or reference path of the translation unit.
        status: Parse status per DSN-ANA-090: 'parsed' on success, 'failed' on error.
        diagnostics: Sequence of normalized diagnostics in parse order.
        translation_unit: Handle to the underlying libclang TranslationUnit (if available).
    """

    source_path: str
    status: str  # "parsed" | "failed" (DSN-ANA-090)
    diagnostics: tuple[Diagnostic, ...] = field(default_factory=tuple)
    translation_unit: Any = field(default=None, repr=False)
    arguments: tuple[str, ...] = field(default_factory=tuple)
    include_dirs: tuple[str, ...] = field(default_factory=tuple)
    working_directory: str = ""  # where a relative source path is read from

    @property
    def is_parsed(self) -> bool:
        """Return True if status is 'parsed'."""
        return self.status == "parsed"

    @property
    def is_failed(self) -> bool:
        """Return True if status is 'failed'."""
        return self.status == "failed"

    @property
    def has_errors(self) -> bool:
        """Return True if any diagnostic is an error or fatal diagnostic."""
        return any(d.is_error for d in self.diagnostics)

    @property
    def errors(self) -> tuple[Diagnostic, ...]:
        """Return all error and fatal diagnostics."""
        return tuple(d for d in self.diagnostics if d.is_error)

    @property
    def warnings(self) -> tuple[Diagnostic, ...]:
        """Return all warning diagnostics."""
        return tuple(d for d in self.diagnostics if d.severity == "warning")

    def to_dict(self) -> dict[str, Any]:
        """Return dictionary representation matching SDD-002 S4.1 unit shape."""
        return {
            "path": self.source_path,
            "status": self.status,
            "diagnostics": [d.to_dict() for d in self.diagnostics],
        }

    def to_json(self, *, indent: int | None = None) -> str:
        """Return deterministic canonical JSON representation."""
        return canonical_json(self.to_dict(), indent=indent)


# ParseResult is an alias for ParsedTranslationUnit
ParseResult = ParsedTranslationUnit


@dataclass(frozen=True)
class SourceLocation:
    """Source file path, line number, and origin.

    Attributes:
        file: Normalized relative source file path.
        line: 1-indexed source line number.
        origin: 'project' | 'include' | 'external'.
    """

    file: str
    line: int
    origin: str | None = "project"

    def to_dict(self) -> dict[str, Any]:
        """Return dictionary representation."""
        res: dict[str, Any] = {"file": self.file, "line": self.line}
        if self.origin is not None:
            res["origin"] = self.origin
        return res

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> SourceLocation:
        """Create SourceLocation from dictionary representation."""
        return cls(
            file=data.get("file", ""),
            line=int(data.get("line", 0)),
            origin=data.get("origin", "project"),
        )


@dataclass(frozen=True)
class ParameterModel:
    """Function or callback parameter description.

    Schema 1.7: ``is_const`` / ``is_volatile`` are the parameter type's
    *top-level* qualifiers as declared — ``const int x`` and ``int * const p``
    have ``is_const``, while ``const int *p`` has none (the pointee's const
    rides in the type graph). Serialized only when True, so pre-1.7 documents
    keep their exact shape.
    """

    name: str
    type: str
    direction: str = "unknown"  # "in" | "unknown" (SDD-002 §4.1)
    value_range: RangeModel | None = None
    is_const: bool = False
    is_volatile: bool = False

    def to_dict(self) -> dict[str, Any]:
        """Return dictionary representation."""
        res: dict[str, Any] = {
            "name": self.name,
            "type": self.type,
            "direction": self.direction,
        }
        if self.value_range is not None:
            res["value_range"] = self.value_range.to_dict()
        if self.is_const:
            res["is_const"] = True
        if self.is_volatile:
            res["is_volatile"] = True
        return res

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ParameterModel:
        """Create ParameterModel from dictionary representation."""
        return cls(
            name=data.get("name", ""),
            type=data.get("type", ""),
            direction=data.get("direction", "unknown"),
            value_range=RangeModel.from_dict(data["value_range"])
            if isinstance(data.get("value_range"), dict)
            else None,
            is_const=bool(data.get("is_const", False)),
            is_volatile=bool(data.get("is_volatile", False)),
        )


@dataclass(frozen=True)
class GlobalAccessModel:
    """Global or file-static variable access by a function."""

    name: str
    access: str  # "r" | "w" | "rw" (SDD-002 §4.1)

    def to_dict(self) -> dict[str, Any]:
        """Return dictionary representation."""
        return {
            "name": self.name,
            "access": self.access,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> GlobalAccessModel:
        """Create GlobalAccessModel from dictionary representation."""
        return cls(
            name=data.get("name", ""),
            access=data.get("access", "r"),
        )


CALL_CLASSIFICATIONS: tuple[str, ...] = ("internal", "external", "library", "unresolved")
CALL_VIA: tuple[str, ...] = ("direct", "function_pointer", "undeclared")


@dataclass(frozen=True)
class CallModel:
    """One call site inside a function body (SDD-002 §4.1 ``calls[]``, schema 1.3).

    classification: ``internal`` (defined in the unit under test or in a header it includes), ``external``
    (declared outside the unit and not a system header), ``library`` (declared in a
    system header), or ``unresolved`` (no declared target).
    via: ``direct`` (named callee with a declaration), ``function_pointer`` (indirect
    call; ``callee`` is empty because the target is never guessed), or ``undeclared``
    (implicit declaration with no prototype anywhere in the translation unit).

    Implements: TOOL-PAR-060, DSN-ANA-030.
    """

    callee: str
    classification: str
    via: str
    line: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "callee": self.callee,
            "classification": self.classification,
            "via": self.via,
            "line": self.line,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> CallModel:
        return cls(
            callee=data.get("callee", ""),
            classification=data.get("classification", "unresolved"),
            via=data.get("via", "function_pointer"),
            line=int(data.get("line", 0)),
        )


@dataclass(frozen=True)
class FunctionModel:
    """Extracted function interface and variable accesses.

    Implements: TOOL-PAR-030, TOOL-PAR-050, DSN-ANA-020.
    """

    name: str
    linkage: str  # "external" | "internal"
    storage_class: str  # "none" | "static"
    location: SourceLocation
    return_type: str  # "ref:type.<id>"
    parameters: tuple[ParameterModel, ...] = field(default_factory=tuple)
    globals: tuple[GlobalAccessModel, ...] = field(default_factory=tuple)
    calls: tuple[CallModel, ...] = field(default_factory=tuple)
    # TOOL-PAR-120 (WP-ANA-05, schema 1.8): cyclomatic complexity. Optional;
    # omitted from to_dict() while unset so the persisted SDD-002 §4.1 shape
    # is unchanged until the schema bump lands.
    complexity: int | None = None
    # Schema 1.5 (function extent): 1-indexed first and last source line of
    # the definition, populated by extraction. Optional; omitted from to_dict()
    # while unset so pre-1.5 documents keep their exact shape.
    start_line: int | None = None
    end_line: int | None = None

    def to_dict(self) -> dict[str, Any]:
        """Return dictionary representation matching SDD-002 §4.1."""
        result: dict[str, Any] = {
            "name": self.name,
            "linkage": self.linkage,
            "storage_class": self.storage_class,
            "location": self.location.to_dict(),
            "return_type": self.return_type,
            "parameters": [p.to_dict() for p in self.parameters],
            "globals": [g.to_dict() for g in self.globals],
            "calls": [c.to_dict() for c in self.calls],
        }
        if self.complexity is not None:
            result["complexity"] = self.complexity
        if self.start_line is not None:
            result["start_line"] = self.start_line
        if self.end_line is not None:
            result["end_line"] = self.end_line
        return result

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> FunctionModel:
        """Create FunctionModel from dictionary representation."""
        loc_data = data.get("location", {})
        loc = SourceLocation.from_dict(loc_data) if isinstance(loc_data, dict) else SourceLocation("", 0)
        return cls(
            name=data.get("name", ""),
            linkage=data.get("linkage", "external"),
            storage_class=data.get("storage_class", "none"),
            location=loc,
            return_type=data.get("return_type", ""),
            parameters=tuple(ParameterModel.from_dict(p) for p in data.get("parameters", [])),
            globals=tuple(GlobalAccessModel.from_dict(g) for g in data.get("globals", [])),
            calls=tuple(CallModel.from_dict(c) for c in data.get("calls", [])),
            complexity=data.get("complexity"),
            start_line=int(data["start_line"]) if data.get("start_line") is not None else None,
            end_line=int(data["end_line"]) if data.get("end_line") is not None else None,
        )


@dataclass(frozen=True)
class StructMemberModel:
    """Member field of a struct or union."""

    name: str
    type: str  # "ref:type.<id>"
    bit_width: int | None = None
    value_range: RangeModel | None = None

    def to_dict(self) -> dict[str, Any]:
        """Return dictionary representation."""
        res: dict[str, Any] = {"name": self.name, "type": self.type}
        if self.bit_width is not None:
            res["bit_width"] = self.bit_width
        if self.value_range is not None:
            res["value_range"] = self.value_range.to_dict()
        return res

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> StructMemberModel:
        """Create StructMemberModel from dictionary representation."""
        return cls(
            name=data.get("name", ""),
            type=data.get("type", ""),
            bit_width=data.get("bit_width"),
            value_range=RangeModel.from_dict(data["value_range"])
            if isinstance(data.get("value_range"), dict)
            else None,
        )


@dataclass(frozen=True)
class EnumeratorModel:
    """Constant value within an enumeration."""

    name: str
    value: int

    def to_dict(self) -> dict[str, Any]:
        """Return dictionary representation."""
        return {"name": self.name, "value": self.value}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> EnumeratorModel:
        """Create EnumeratorModel from dictionary representation."""
        return cls(
            name=data.get("name", ""),
            value=int(data.get("value", 0)),
        )


@dataclass(frozen=True)
class TypeModel:
    """Type entry in the S1 type graph.

    Implements: TOOL-PAR-040, DSN-ANA-020.
    """

    kind: str  # "struct" | "union" | "enum" | "typedef" | "function_pointer" | "builtin" | "pointer" | "array"
    name: str | None = None
    location: SourceLocation | None = None
    underlying_type: str | None = None
    target: str | None = None
    element_type: str | None = None
    size: int | None = None
    is_const: bool | None = None
    return_type: str | None = None
    parameters: tuple[ParameterModel, ...] = field(default_factory=tuple)
    members: tuple[StructMemberModel, ...] = field(default_factory=tuple)
    enumerators: tuple[EnumeratorModel, ...] = field(default_factory=tuple)
    is_anonymous: bool = False
    value_range: RangeModel | None = None
    dimensions: tuple[DimensionModel, ...] = field(default_factory=tuple)
    #: Schema 1.10, struct/union only: ``packed``, ``aligned(N)``, ``packed,aligned(N)``, ``pack(N)``
    #: or ``custom`` when the members alone do not give the record's layout.
    layout: str | None = None

    def to_dict(self) -> dict[str, Any]:
        """Return dictionary representation conforming to SDD-002 §4.1."""
        res: dict[str, Any] = {"kind": self.kind}
        if self.name is not None:
            res["name"] = self.name
        if self.location is not None:
            res["location"] = self.location.to_dict()
        if self.is_anonymous:
            res["is_anonymous"] = True
        if self.value_range is not None:
            res["value_range"] = self.value_range.to_dict()

        if self.kind in ("struct", "union"):
            res["members"] = [m.to_dict() for m in self.members]
            if self.layout is not None:
                res["layout"] = self.layout
        elif self.kind == "enum":
            res["enumerators"] = [e.to_dict() for e in self.enumerators]
            if self.underlying_type is not None:
                res["underlying_type"] = self.underlying_type
        elif self.kind == "typedef":
            if self.underlying_type is not None:
                res["underlying_type"] = self.underlying_type
        elif self.kind == "function_pointer":
            if self.return_type is not None:
                res["return_type"] = self.return_type
            res["parameters"] = [p.to_dict() for p in self.parameters]
        elif self.kind == "pointer":
            if self.target is not None:
                res["target"] = self.target
            if self.is_const is not None:
                res["is_const"] = self.is_const
        elif self.kind == "array":
            if self.element_type is not None:
                res["element_type"] = self.element_type
            res["size"] = self.size
            if self.dimensions:
                res["dimensions"] = [d.to_dict() for d in self.dimensions]
        elif self.kind == "builtin" and self.name is not None:
            res["name"] = self.name

        return res

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> TypeModel:
        """Create TypeModel from dictionary representation."""
        loc_data = data.get("location")
        loc = SourceLocation.from_dict(loc_data) if isinstance(loc_data, dict) else None
        return cls(
            kind=data.get("kind", "builtin"),
            name=data.get("name"),
            location=loc,
            underlying_type=data.get("underlying_type"),
            target=data.get("target"),
            element_type=data.get("element_type"),
            size=data.get("size"),
            is_const=data.get("is_const"),
            return_type=data.get("return_type"),
            parameters=tuple(ParameterModel.from_dict(p) for p in data.get("parameters", [])),
            members=tuple(StructMemberModel.from_dict(m) for m in data.get("members", [])),
            enumerators=tuple(EnumeratorModel.from_dict(e) for e in data.get("enumerators", [])),
            is_anonymous=bool(data.get("is_anonymous", False)),
            value_range=RangeModel.from_dict(data["value_range"])
            if isinstance(data.get("value_range"), dict)
            else None,
            dimensions=tuple(
                DimensionModel.from_dict(d) for d in data.get("dimensions", [])
            ),
            layout=data.get("layout"),
        )


@dataclass(frozen=True)
class ConstructOccurrenceModel:
    """One occurrence of an unsupported construct with its owner (TOOL-PAR-140).

    Schema 1.5: the inventory records *every* occurrence instead of only the
    first, naming the function that owns it and where that owner was defined.
    ``count`` on the entry remains the total number of occurrences; when
    ``occurrences`` is non-empty it equals ``len(occurrences)``.
    """

    function: str
    location: SourceLocation | None = None
    detail: str | None = None

    def to_dict(self) -> dict[str, Any]:
        """Return dictionary representation."""
        res: dict[str, Any] = {"function": self.function}
        if self.detail is not None:
            res["detail"] = self.detail
        if self.location is not None:
            res["location"] = self.location.to_dict()
        return res

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ConstructOccurrenceModel:
        """Create ConstructOccurrenceModel from dictionary representation."""
        loc = data.get("location")
        return cls(
            function=data.get("function", ""),
            detail=data.get("detail"),
            location=SourceLocation.from_dict(loc) if isinstance(loc, dict) else None,
        )


@dataclass(frozen=True)
class UnsupportedConstructModel:
    """One recorded construct the analyzer does not support (TOOL-PAR-140).

    ``count`` groups repeated occurrences of the same kind; ``location`` is
    the first occurrence when known. Schema 1.5 additionally records every
    occurrence in ``occurrences`` (owner function and location), in walk
    order; it is omitted from to_dict() while empty so pre-1.5 documents keep
    their exact shape.
    """

    kind: str
    count: int = 1
    detail: str | None = None
    location: SourceLocation | None = None
    occurrences: tuple[ConstructOccurrenceModel, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        """Return dictionary representation."""
        res: dict[str, Any] = {"kind": self.kind, "count": self.count}
        if self.detail is not None:
            res["detail"] = self.detail
        if self.location is not None:
            res["location"] = self.location.to_dict()
        if self.occurrences:
            res["occurrences"] = [o.to_dict() for o in self.occurrences]
        return res

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> UnsupportedConstructModel:
        """Create UnsupportedConstructModel from dictionary representation."""
        loc = data.get("location")
        return cls(
            kind=data.get("kind", ""),
            count=int(data.get("count", 1)),
            detail=data.get("detail"),
            location=SourceLocation.from_dict(loc) if isinstance(loc, dict) else None,
            occurrences=tuple(
                ConstructOccurrenceModel.from_dict(o) for o in data.get("occurrences", [])
            ),
        )


@dataclass(frozen=True)
class GlobalVariableModel:
    """A global or file-static variable with type and initial-value presence.

    Schema 1.5: recorded per unit so a harness can reach file-static data
    (TOOL-PAR-050). ``type`` is a ``ref:type.*`` id resolvable in the model's
    type graph; ``has_initializer`` says whether the recorded declaration
    carries an initial value (a tentative definition does not);
    ``storage_class`` is ``"none" | "static" | "extern"``.

    Schema 1.7: ``is_const`` / ``is_volatile`` are the declaration's
    *top-level* type qualifiers — ``const int g_limit;`` and
    ``int * const g;`` have ``is_const``, while ``const int *g;`` has none
    (the pointee's const rides in the type graph, ``TypeModel.is_const``).
    The type builder strips qualifiers from shared type-graph nodes, so the
    declaration owns them. Serialized only when True, so pre-1.7 documents
    keep their exact shape.
    """

    name: str
    type: str
    has_initializer: bool
    storage_class: str = "none"
    location: SourceLocation | None = None
    is_const: bool = False
    is_volatile: bool = False

    def to_dict(self) -> dict[str, Any]:
        """Return dictionary representation."""
        res: dict[str, Any] = {
            "name": self.name,
            "type": self.type,
            "has_initializer": self.has_initializer,
            "storage_class": self.storage_class,
        }
        if self.location is not None:
            res["location"] = self.location.to_dict()
        if self.is_const:
            res["is_const"] = True
        if self.is_volatile:
            res["is_volatile"] = True
        return res

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> GlobalVariableModel:
        """Create GlobalVariableModel from dictionary representation."""
        loc = data.get("location")
        return cls(
            name=data.get("name", ""),
            type=data.get("type", ""),
            has_initializer=bool(data.get("has_initializer", False)),
            storage_class=data.get("storage_class", "none"),
            location=SourceLocation.from_dict(loc) if isinstance(loc, dict) else None,
            is_const=bool(data.get("is_const", False)),
            is_volatile=bool(data.get("is_volatile", False)),
        )


@dataclass(frozen=True)
class ConditionModel:
    """One condition of a decision, in source order (schema 1.6)."""

    line: int
    column: int
    expression: str
    constant: bool = False
    # Under an odd number of ``!``: GCC reports such a condition inverted.
    negated: bool = False

    def to_dict(self) -> dict[str, Any]:
        """Return dictionary representation."""
        res: dict[str, Any] = {"line": self.line, "column": self.column, "expression": self.expression}
        if self.constant:
            res["constant"] = True
        if self.negated:
            res["negated"] = True
        return res

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ConditionModel:
        """Create ConditionModel from dictionary representation."""
        return cls(
            line=data.get("line", 0),
            column=data.get("column", 0),
            expression=data.get("expression", ""),
            constant=bool(data.get("constant", False)),
            negated=bool(data.get("negated", False)),
        )


@dataclass(frozen=True)
class DecisionModel:
    """One boolean decision of a function (schema 1.6, TOOL-PAR-150).

    ``line`` is where GCC was observed to attach its record; ``start_line``
    and ``end_line`` bound the decision.
    """

    function: str
    kind: str
    line: int
    column: int
    start_line: int
    end_line: int
    expression: str
    conditions: tuple[ConditionModel, ...] = field(default_factory=tuple)
    macro: bool = False

    def to_dict(self) -> dict[str, Any]:
        """Return dictionary representation."""
        res: dict[str, Any] = {
            "function": self.function,
            "kind": self.kind,
            "line": self.line,
            "column": self.column,
            "start_line": self.start_line,
            "end_line": self.end_line,
            "expression": self.expression,
            "conditions": [c.to_dict() for c in self.conditions],
        }
        if self.macro:
            res["macro"] = True
        return res

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> DecisionModel:
        """Create DecisionModel from dictionary representation."""
        return cls(
            function=data.get("function", ""),
            kind=data.get("kind", ""),
            line=data.get("line", 0),
            column=data.get("column", 0),
            start_line=data.get("start_line", 0),
            end_line=data.get("end_line", 0),
            expression=data.get("expression", ""),
            conditions=tuple(ConditionModel.from_dict(c) for c in data.get("conditions", [])),
            macro=bool(data.get("macro", False)),
        )


@dataclass(frozen=True)
class DecisionInventoryModel:
    """Explicit decision inventory with recorded completeness (TOOL-PAR-150).

    ``status`` is fail-closed on read: "not_extracted" | "partial" |
    "complete"; anything else is rejected by the reader (SDD-002 §3).
    """

    status: str = "not_extracted"
    detail: str | None = None

    def to_dict(self) -> dict[str, Any]:
        """Return dictionary representation."""
        res: dict[str, Any] = {"status": self.status}
        if self.detail is not None:
            res["detail"] = self.detail
        return res

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> DecisionInventoryModel:
        """Create DecisionInventoryModel from dictionary representation."""
        if not isinstance(data, dict):
            data = {}
        return cls(
            status=data.get("status", "not_extracted"),
            detail=data.get("detail"),
        )


@dataclass(frozen=True)
class UnitFailureModel:
    """Named reason a translation unit could not be analysed (TOOL-PAR-130).

    ``reason`` and ``code`` come from the ectt error model (TASK-006): ``reason``
    is the stable machine value and ``code`` the concrete exception class name.
    ``message`` is deterministic text: the first error diagnostic for a unit that
    parsed with errors, otherwise a fixed description. Absolute paths and raw
    libclang exception strings are deliberately not stored.
    """

    reason: str
    code: str
    category: str
    message: str

    def to_dict(self) -> dict[str, Any]:
        """Return dictionary representation."""
        return {
            "reason": self.reason,
            "code": self.code,
            "category": self.category,
            "message": self.message,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> UnitFailureModel:
        """Create UnitFailureModel from dictionary representation."""
        return cls(
            reason=str(data.get("reason", "")),
            code=str(data.get("code", "")),
            category=str(data.get("category", "")),
            message=str(data.get("message", "")),
        )


@dataclass(frozen=True)
class PrototypeModel:
    """What an external direct callee looks like, spelled as C (schema 1.9, TOOL-STB-010).

    ``header`` is the file that declares it, or None when the unit's own source does.
    ``unsupported`` names why no stub can be written from this record.
    """

    name: str
    return_type: str
    parameters: tuple[tuple[str, str], ...] = ()  # (C type, parameter name)
    header: str | None = None
    unsupported: str | None = None

    def to_dict(self) -> dict[str, Any]:
        """Return dictionary representation."""
        return {
            "name": self.name,
            "return_type": self.return_type,
            "parameters": [list(pair) for pair in self.parameters],
            **({"header": self.header} if self.header is not None else {}),
            **({"unsupported": self.unsupported} if self.unsupported is not None else {}),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> PrototypeModel:
        """Create PrototypeModel from dictionary representation."""
        return cls(
            name=data.get("name", ""),
            return_type=data.get("return_type", ""),
            parameters=tuple((str(t), str(n)) for t, n in data.get("parameters", [])),
            header=data.get("header"),
            unsupported=data.get("unsupported"),
        )


@dataclass(frozen=True)
class AnalysisUnit:
    """Extracted unit containing functions, types, and diagnostics.

    Implements: TOOL-PAR-030, TOOL-PAR-040, TOOL-PAR-050, DSN-ANA-020.
    """

    path: str
    status: str
    diagnostics: tuple[Diagnostic, ...] = field(default_factory=tuple)
    functions: tuple[FunctionModel, ...] = field(default_factory=tuple)
    types: dict[str, TypeModel] = field(default_factory=dict)
    unsupported_constructs: tuple[UnsupportedConstructModel, ...] = field(default_factory=tuple)
    failure: UnitFailureModel | None = None
    # Schema 1.5 (global-variable inventory): globals and file-static variables
    # of the unit with type and initial-value presence, sorted deterministically.
    # Optional; omitted from to_dict() while empty so pre-1.5 documents keep
    # their exact shape. A failed unit carries none.
    global_variables: tuple[GlobalVariableModel, ...] = field(default_factory=tuple)
    # Schema 1.6: the unit's decisions. None means not extracted (pre-1.6 or
    # hand-built); an empty tuple means extracted and there are none.
    # ``decisions_complete`` is False when some construct could not be walked.
    decisions: tuple[DecisionModel, ...] | None = None
    decisions_complete: bool = True
    # Schema 1.9: the external direct callees, sorted by name; omitted while empty.
    external_prototypes: tuple[PrototypeModel, ...] = field(default_factory=tuple)

    def _prototype_fields(self) -> dict[str, Any]:
        if not self.external_prototypes:
            return {}
        return {"external_prototypes": [p.to_dict() for p in self.external_prototypes]}

    def _decision_fields(self) -> dict[str, Any]:
        if self.decisions is None:
            return {}
        res: dict[str, Any] = {"decisions": [d.to_dict() for d in self.decisions]}
        if not self.decisions_complete:
            res["decisions_complete"] = False
        return res

    def to_dict(self) -> dict[str, Any]:
        """Return dictionary representation matching SDD-002 §4.1 unit shape."""
        return {
            "path": self.path,
            "status": self.status,
            "diagnostics": [d.to_dict() for d in self.diagnostics],
            "functions": [f.to_dict() for f in self.functions],
            "types": {k: self.types[k].to_dict() for k in sorted(self.types.keys())},
            "unsupported_constructs": [u.to_dict() for u in self.unsupported_constructs],
            **({"global_variables": [g.to_dict() for g in self.global_variables]} if self.global_variables else {}),
            **self._decision_fields(),
            **self._prototype_fields(),
            **({"failure": self.failure.to_dict()} if self.failure is not None else {}),
        }

    def to_dict_without_types(self) -> dict[str, Any]:
        """Return dictionary representation matching SDD-002 §4.1 unit shape in model document."""
        return {
            "path": self.path,
            "status": self.status,
            "diagnostics": [d.to_dict() for d in self.diagnostics],
            "functions": [f.to_dict() for f in self.functions],
            "unsupported_constructs": [u.to_dict() for u in self.unsupported_constructs],
            **({"global_variables": [g.to_dict() for g in self.global_variables]} if self.global_variables else {}),
            **self._decision_fields(),
            **self._prototype_fields(),
            "cfg": None,
            **({"failure": self.failure.to_dict()} if self.failure is not None else {}),
        }

    def to_json(self, *, indent: int | None = 2) -> str:
        """Return deterministic canonical JSON representation."""
        return canonical_json(self.to_dict(), indent=indent)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> AnalysisUnit:
        """Create AnalysisUnit from dictionary representation."""
        types_raw = data.get("types", {})
        return cls(
            path=data.get("path", ""),
            status=data.get("status", "parsed"),
            diagnostics=tuple(Diagnostic.from_dict(d) for d in data.get("diagnostics", [])),
            functions=tuple(FunctionModel.from_dict(f) for f in data.get("functions", [])),
            types={k: TypeModel.from_dict(v) for k, v in types_raw.items()} if isinstance(types_raw, dict) else {},
            unsupported_constructs=tuple(
                UnsupportedConstructModel.from_dict(u) for u in data.get("unsupported_constructs", [])
            ),
            failure=UnitFailureModel.from_dict(data["failure"]) if isinstance(data.get("failure"), dict) else None,
            global_variables=tuple(
                GlobalVariableModel.from_dict(g) for g in data.get("global_variables", [])
            ),
            decisions=(
                tuple(DecisionModel.from_dict(d) for d in data["decisions"])
                if isinstance(data.get("decisions"), list)
                else None
            ),
            decisions_complete=bool(data.get("decisions_complete", True)),
            external_prototypes=tuple(PrototypeModel.from_dict(p) for p in data.get("external_prototypes", [])),
        )


@dataclass(frozen=True)
class InputFileModel:
    """Translation unit main source file reference and content digest."""

    path: str
    digest: str

    def to_dict(self) -> dict[str, Any]:
        """Return dictionary representation."""
        return {"path": self.path, "digest": self.digest}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> InputFileModel:
        """Create InputFileModel from dictionary representation."""
        return cls(path=data.get("path", ""), digest=data.get("digest", ""))


@dataclass(frozen=True)
class ProvenanceModel:
    """Tool version, front-end details, timestamp, and input digests for an analysis model."""

    tool_version: str
    front_end: str
    generated_at: str
    inputs: tuple[InputFileModel, ...] = field(default_factory=tuple)

    def to_dict(self) -> dict[str, Any]:
        """Return dictionary representation."""
        return {
            "tool_version": self.tool_version,
            "front_end": self.front_end,
            "generated_at": self.generated_at,
            "inputs": [i.to_dict() for i in sorted(self.inputs, key=lambda inp: inp.path)],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ProvenanceModel:
        """Create ProvenanceModel from dictionary representation."""
        return cls(
            tool_version=data.get("tool_version", ""),
            front_end=data.get("front_end", ""),
            generated_at=data.get("generated_at", ""),
            inputs=tuple(InputFileModel.from_dict(i) for i in data.get("inputs", [])),
        )


@dataclass(frozen=True)
class AnalysisModel:
    """Top-level S1 Analysis Model document.

    Implements: SDD-002 §4.1, DSN-ANA-070.
    Satisfies: TOOL-PAR-100, TOOL-PAR-110, TOOL-PAR-150.
    """

    provenance: ProvenanceModel
    units: tuple[AnalysisUnit, ...] = field(default_factory=tuple)
    types: dict[str, TypeModel] = field(default_factory=dict)
    schema_version: str = "1.2"
    capabilities: dict[str, bool] = field(default_factory=lambda: {"cfg": False})
    decision_inventory: DecisionInventoryModel = field(default_factory=DecisionInventoryModel)

    def to_dict(self) -> dict[str, Any]:
        """Return dictionary representation conforming to SDD-002 §4.1."""
        return {
            "schema_version": self.schema_version,
            "provenance": self.provenance.to_dict(),
            "units": [u.to_dict_without_types() for u in self.units],
            "types": {k: self.types[k].to_dict() for k in sorted(self.types.keys())},
            "capabilities": dict(self.capabilities),
            "decision_inventory": self.decision_inventory.to_dict(),
        }

    def to_json(self, *, indent: int | None = 2) -> str:
        """Return deterministic canonical JSON representation with schema_version first."""
        return canonical_json(self.to_dict(), indent=indent, first_keys=("schema_version",))

    def to_json_bytes(self, *, indent: int | None = 2) -> bytes:
        """Return UTF-8 encoded canonical JSON bytes with schema_version first."""
        return canonical_json_bytes(self.to_dict(), indent=indent, first_keys=("schema_version",))

    def content_digest(self) -> str:
        """Compute stable content digest excluding provenance.generated_at."""
        doc = self.to_dict()
        if "provenance" in doc and isinstance(doc["provenance"], dict):
            doc["provenance"].pop("generated_at", None)
        return hashlib.sha256(canonical_json_bytes(doc)).hexdigest()

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> AnalysisModel:
        """Create AnalysisModel from dictionary representation."""
        prov = data.get("provenance", {})
        types_raw = data.get("types", {})
        return cls(
            schema_version=data.get("schema_version", "1.2"),
            provenance=ProvenanceModel.from_dict(prov) if isinstance(prov, dict) else ProvenanceModel("", "", ""),
            units=tuple(AnalysisUnit.from_dict(u) for u in data.get("units", [])),
            types={k: TypeModel.from_dict(v) for k, v in types_raw.items()} if isinstance(types_raw, dict) else {},
            capabilities=dict(data.get("capabilities", {"cfg": False})),
            decision_inventory=DecisionInventoryModel.from_dict(data.get("decision_inventory", {})),
        )

"""Stub generation core (WP-GEN-06).

One stub per external function (fed by the WP-ING-05 requirement list), each
with a signature identical to the function it replaces, the forward
declarations and type declarations needed to compile independently, and a
greppable stub marker.

Satisfies: TOOL-STB-010, TOOL-STB-020, TOOL-STB-030.
"""

from __future__ import annotations

from dataclasses import dataclass

from ectt.ana.model import TypeModel
from ectt.gen.errors import GenError
from ectt.gen.globals import spell_type_parts

__all__ = [
    "STUB_MARKER",
    "FunctionSignature",
    "Stub",
    "StubUnit",
    "DuplicateStubError",
    "generate_stubs",
]

STUB_MARKER = "ectt:stub"


class DuplicateStubError(GenError):
    """Raised when two stubs would carry the same function name."""

    def __init__(self, message: str, *, reason: str = "duplicate_stub") -> None:
        super().__init__(message, reason=reason)


@dataclass(frozen=True)
class FunctionSignature:
    """The signature of an external function to stub."""

    name: str
    return_type: str
    parameters: tuple[tuple[str, str], ...] = ()  # (C type, parameter name)

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not self.name.strip():
            raise GenError("stub function name must be a non-empty string", reason="invalid_signature")
        if not isinstance(self.return_type, str) or not self.return_type.strip():
            raise GenError(
                f"stub '{self.name}' return type must be a non-empty string",
                reason="invalid_signature",
            )
        for c_type, parameter_name in self.parameters:
            if not isinstance(c_type, str) or not c_type.strip():
                raise GenError(
                    f"stub '{self.name}' has an empty parameter type",
                    reason="invalid_signature",
                )
            if not isinstance(parameter_name, str) or (
                not parameter_name.strip() and c_type.strip() != "..."
            ):
                raise GenError(
                    f"stub '{self.name}' has an empty parameter name",
                    reason="invalid_signature",
                )

    def signature_text(self) -> str:
        """The canonical signature: identical to what the stub emits (STB-020)."""
        parameters = ", ".join(f"{c_type} {name}" for c_type, name in self.parameters)
        return f"{self.return_type} {self.name}({parameters or 'void'})"


@dataclass(frozen=True)
class Stub:
    """One generated stub."""

    signature: FunctionSignature
    c_text: str


@dataclass(frozen=True)
class StubUnit:
    """The complete stub output for one link unit."""

    stubs: tuple[Stub, ...]
    type_declarations: tuple[str, ...]
    source: str

    def signature_texts(self) -> tuple[str, ...]:
        """Every stub's signature, in unit order."""
        return tuple(stub.signature.signature_text() for stub in self.stubs)


_RETURN_ZERO: dict[str, str] = {
    "int": "return 0;",
    "long": "return 0L;",
    "long long": "return 0LL;",
    "unsigned": "return 0u;",
    "unsigned long": "return 0ul;",
    "unsigned long long": "return 0ull;",
    "short": "return 0;",
    "char": "return 0;",
    "_Bool": "return 0;",
    "bool": "return false;",
    "float": "return 0.0f;",
    "double": "return 0.0;",
    "long double": "return 0.0L;",
    "void": "return;",
}


_QUALIFIER_WORDS = frozenset({"const", "volatile", "restrict", "__restrict"})
_SCALAR_WORDS = frozenset({"signed", "unsigned", "char", "short", "int", "long", "float", "double", "_Bool"})


def _base_spelling(c_type: str) -> str:
    """``c_type`` without pointer stars and qualifiers: the name to declare."""
    return " ".join(word for word in c_type.replace("*", " ").split() if word not in _QUALIFIER_WORDS)


def _is_known_scalar(c_type: str, types: dict[str, TypeModel] | None) -> bool:
    """True when ``(c_type)0`` is certainly valid C: a pointer, an enum or a builtin."""
    if "*" in c_type:
        return True
    name = _base_spelling(c_type)
    if name.startswith("enum ") or name in _RETURN_ZERO:
        return True
    words = name.split()
    if words and all(word in _SCALAR_WORDS for word in words):
        return True
    if types is None:
        return False
    keys = list(_candidate_keys(name))
    seen: set[str] = set()
    while keys:
        key = keys.pop(0)
        model = types.get(key)
        if model is None or key in seen:
            continue
        seen.add(key)
        if model.kind == "typedef" and model.underlying_type:
            if not model.underlying_type.startswith("ref:"):
                return _is_known_scalar(model.underlying_type, types)
            keys = [model.underlying_type[len("ref:"):]]
            continue
        return model.kind in ("builtin", "enum", "pointer", "function_pointer")
    return False


def _default_return(return_type: str, types: dict[str, TypeModel] | None = None) -> str:
    zero = _RETURN_ZERO.get(return_type)
    if zero is not None:
        return f"    {zero} /* {STUB_MARKER}: default value */"
    # ``(struct s)0`` is not C. A compound literal is valid for aggregates and
    # for scalars, so it is also what an unresolved type name gets.
    value = f"({return_type})0" if _is_known_scalar(return_type, types) else f"({return_type}){{0}}"
    return f"    return {value}; /* {STUB_MARKER}: default value */"


def _unused_marks(signature: FunctionSignature) -> str:
    """``(void)name;`` for every named parameter a default body does not read."""
    return "".join(f"    (void){name};\n" for c_type, name in signature.parameters if c_type.strip() != "...")


def _include_lines(headers: tuple[str, ...]) -> list[str]:
    """``#include`` lines for the user headers that declare the stub types."""
    for header in headers:
        if not header.strip() or any(char in header for char in '"\n\r'):
            raise GenError(f"header name {header!r} cannot be written into an #include", reason="invalid_header")
    return [f'#include "{header}"' for header in headers]


def _candidate_keys(ref: str) -> tuple[str, ...]:
    """Type-graph keys a C spelling or model ref could resolve to."""
    if ref.startswith("ref:"):
        return (ref[len("ref:"):],)
    for keyword in ("struct ", "union ", "enum "):
        if ref.startswith(keyword):
            tail = ref[len(keyword):].strip()
            return (f"type.{keyword.strip()}.{tail}", f"type.{tail}")
    return (f"type.{ref.strip()}",)


def _declare(
    key: str,
    types: dict[str, TypeModel],
    declarations: dict[str, int],
    visiting: frozenset[str] = frozenset(),
) -> int:
    """Add the declaration of ``key`` and of the typedefs it needs.

    Returns the dependency depth of what was reached (-1 when nothing needs
    declaring), so a typedef is always written after the typedefs it names.
    What the model cannot spell (an anonymous aggregate or enum) is left out:
    it needs the user's own header.
    """
    model = types.get(key)
    if model is None or key in visiting:
        return -1
    visiting = visiting | {key}
    if model.kind in ("pointer", "array", "function_pointer"):
        refs = [model.target, model.element_type, model.return_type, *(p.type for p in model.parameters)]
        return max(
            (_declare(ref.removeprefix("ref:"), types, declarations, visiting) for ref in refs if ref),
            default=-1,
        )
    if model.kind in ("struct", "union", "enum"):
        if not model.name:
            return -1
        declarations.setdefault(f"typedef {model.kind} {model.name} {model.name};", 0)
        return 0
    if model.kind != "typedef" or not model.name or not model.underlying_type:
        return -1
    underlying = model.underlying_type
    if not underlying.startswith("ref:"):
        declarations.setdefault(f"typedef {underlying} {model.name};", 0)
        return 0
    target_key = underlying[len("ref:"):]
    target = types.get(target_key)
    if target is None:
        return -1
    depth = 0
    # A tag is spelled ``struct x`` and needs no earlier declaration.
    if target.kind not in ("struct", "union", "enum"):
        depth = _declare(target_key, types, declarations, visiting) + 1
    if target.kind == "function_pointer":
        result = spell_type_parts(target.return_type or "", types)
        arguments = [spell_type_parts(p.type, types) for p in target.parameters]
        spelled = [a[0] for a in arguments if a is not None and not a[1]]
        if result is None or len(spelled) != len(arguments):
            return -1
        text = f"typedef {result[0]} (*{model.name})({', '.join(spelled) or 'void'});"
    else:
        parts = spell_type_parts(underlying, types)
        if parts is None:
            return -1
        text = f"typedef {parts[0]} {model.name}{parts[1]};"
    declarations.setdefault(text, depth)
    return depth


def _required_type_declarations(
    signatures: tuple[FunctionSignature, ...],
    types: dict[str, TypeModel] | None,
) -> tuple[str, ...]:
    """Declarations for struct/typedef types used by the signatures (STB-030)."""
    if types is None:
        return ()
    refs: set[str] = set()
    for signature in signatures:
        for c_type, _name in signature.parameters:
            refs.add(c_type)
        refs.add(signature.return_type)
    declarations: dict[str, int] = {}
    for ref in sorted(refs):
        name = ref if ref.startswith("ref:") else _base_spelling(ref)
        for key in _candidate_keys(name):
            if key in types:
                _declare(key, types, declarations)
                break
    return tuple(sorted(declarations, key=lambda text: (declarations[text], text)))


def generate_stubs(
    signatures: tuple[FunctionSignature, ...],
    *,
    types: dict[str, TypeModel] | None = None,
    headers: tuple[str, ...] = (),
) -> StubUnit:
    """Generate one stub per external signature, deterministically ordered.

    ``headers`` names the user headers that declare the types of the
    signatures. When given they are included and nothing is synthesised;
    by-value aggregates and anonymous types need them.
    """
    seen: set[str] = set()
    for signature in signatures:
        if signature.name in seen:
            raise DuplicateStubError(
                f"two stubs would be generated for '{signature.name}'"
            )
        seen.add(signature.name)
    ordered = tuple(sorted(signatures, key=lambda sig: sig.name))
    includes = _include_lines(headers)
    type_declarations = () if includes else _required_type_declarations(ordered, types)
    stubs: list[Stub] = []
    lines: list[str] = [
        "/* Generated by ectt - do not edit. Stubs for external functions. */",
        "",
    ]
    lines.extend(includes)
    lines.extend(type_declarations)
    if includes or type_declarations:
        lines.append("")
    for signature in ordered:
        parameters = ", ".join(f"{c_type} {name}" for c_type, name in signature.parameters)
        definition = (
            f"{signature.return_type} {signature.name}({parameters or 'void'}) {{\n"
            f"{_unused_marks(signature)}"
            f"{_default_return(signature.return_type, types)}\n"
            f"}}"
        )
        stubs.append(Stub(signature=signature, c_text=definition))
        lines.append(definition)
        lines.append("")
    return StubUnit(
        stubs=tuple(stubs),
        type_declarations=type_declarations,
        source="\n".join(lines),
    )

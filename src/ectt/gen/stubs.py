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
from ectt.gen.errors import GenError, UnsupportedByValueTypeError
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


def _needs_definition(c_type: str) -> bool:
    """True when a signature spelling uses its type by value.

    A trailing ``*`` is a pointer and a ``[...]`` an array parameter (which
    decays to a pointer) — both accept incomplete types. Everything else
    binds the type by value and needs its full definition to compile.
    """
    stripped = c_type.strip()
    return not stripped.endswith("*") and "[" not in stripped


def _ends_in_typedef(model: TypeModel, types: dict[str, TypeModel]) -> bool:
    """Whether the type, or what its pointers and arrays lead to, is a typedef."""
    seen: set[str] = set()
    while model.kind in ("pointer", "array"):
        ref = (model.target or model.element_type or "").removeprefix("ref:")
        if ref in seen or ref not in types:
            return False
        seen.add(ref)
        model = types[ref]
    return model.kind == "typedef"


def _member_lines(
    model: TypeModel,
    types: dict[str, TypeModel],
    declarations: dict[str, int],
    visiting: frozenset[str],
    refusals: list[str],
) -> tuple[list[str], int] | None:
    """The body lines of a struct/union definition, definitions declared first.

    A by-value member of struct/union/enum kind has its own definition
    emitted first; a pointer member needs only the forward tag. Returns
    ``None`` (with the refusal named) when a member cannot be spelled from
    the model — the caller refuses the whole type instead of emitting C that
    cannot compile. The returned depth is what the emitted body sits at.
    """
    lines: list[str] = []
    depth = -1
    for member in model.members:
        ref = member.type
        if ref.startswith("ref:"):
            target = types.get(ref.removeprefix("ref:"))
            # Follow typedefs to the by-value aggregate the spelling binds to:
            # its definition (and tag typedefs) must precede this one.
            probe, seen = target, set()
            while (
                probe is not None
                and probe.kind == "typedef"
                and probe.underlying_type
                and probe.underlying_type.startswith("ref:")
            ):
                chain_key = probe.underlying_type[len("ref:"):]
                if chain_key in seen:
                    break
                seen.add(chain_key)
                probe = types.get(chain_key)
            if probe is not None and probe.kind in ("struct", "union", "enum"):
                if not probe.name and target is not None and target.kind != "typedef":
                    # A direct anonymous aggregate member cannot be spelled by name.
                    return None
                member_depth = _declare(
                    ref.removeprefix("ref:"), types, declarations, visiting, True, refusals
                )
                if member_depth < 0:
                    return None
                depth = max(depth, member_depth)
            elif target is not None and _ends_in_typedef(target, types):
                # A typedef member (``uint8_t``) has to be declared before the body names it.
                # A plain ``struct x *`` does not, and declaring it would change existing stub files.
                member_key = ref.removeprefix("ref:")
                depth = max(depth, _declare(member_key, types, declarations, visiting, True, refusals))
        parts = spell_type_parts(ref, types)
        if parts is None:
            return None
        bit = f" : {member.bit_width}" if member.bit_width is not None else ""
        lines.append(f"  {parts[0]} {member.name}{parts[1]}{bit};")
    return lines, depth + 1


def _record_text(head: str, lines: list[str], name: str, layout: str | None) -> str:
    """``head { lines } name;``, written so it is laid out as the unit's definition was."""
    pragma = layout is not None and layout.startswith("pack(")
    attribute = "" if layout is None or pragma else f" __attribute__(({layout}))"
    text = f"{head} {{\n" + "\n".join(lines) + f"\n}}{attribute}{name};"
    if layout is None or not pragma:
        return text
    # One string: the sort by depth and text must not separate the pragma from its record.
    return f"#pragma pack(push, {layout[len('pack('):-1]})\n{text}\n#pragma pack(pop)"


def _definition_of(
    key: str,
    model: TypeModel,
    types: dict[str, TypeModel],
    declarations: dict[str, int],
    visiting: frozenset[str],
    refusals: list[str],
) -> int:
    """Emit the full definition of a named struct/union/enum; its depth.

    Enumerators are emitted with their recorded values (libclang computes the
    implicit ones, so the spelling is semantically identical to the source).
    """
    if model.kind == "enum":
        if not model.enumerators:
            refusals.append(f"enum {model.name} (used by value; no enumerators recorded)")
            return -1
        body = ",\n".join(f"  {e.name} = {e.value}" for e in model.enumerators)
        declarations.setdefault(f"enum {model.name} {{\n{body}\n}};", 0)
        return 0
    if not model.members:
        refusals.append(f"{model.kind} {model.name} (used by value; no definition in the analysis model)")
        return -1
    if model.layout == "custom":
        refusals.append(f"{model.kind} {model.name} (used by value; the model cannot write its layout)")
        return -1
    built = _member_lines(model, types, declarations, visiting, refusals)
    if built is None:
        refusals.append(f"{model.kind} {model.name} (used by value; members not spellable from the model)")
        return -1
    lines, depth = built
    declarations.setdefault(_record_text(f"{model.kind} {model.name}", lines, "", model.layout), depth)
    return depth


def _declare(
    key: str,
    types: dict[str, TypeModel],
    declarations: dict[str, int],
    visiting: frozenset[str] = frozenset(),
    needs_definition: bool = False,
    refusals: list[str] | None = None,
) -> int:
    """Add the declaration (or definition) of ``key`` and of the types it needs.

    Returns the dependency depth of what was reached (-1 when nothing needs
    declaring), so a declaration is always written after the ones it names.
    ``needs_definition`` is set when a spelling uses the type by value: the
    full definition is emitted from the recorded members/enumerators instead
    of a forward tag, and an incomplete or anonymous type is refused by name
    (``refusals``) rather than left as C that does not compile. An anonymous
    enum behind a typedef is always defined, from its enumerators. What the
    model cannot spell otherwise is left out: it needs the user's header.
    """
    model = types.get(key)
    if model is None or key in visiting:
        return -1
    visiting = visiting | {key}
    if model.kind in ("pointer", "array", "function_pointer"):
        # Used through indirection: no definition is needed for the target.
        refs = [model.target, model.element_type, model.return_type, *(p.type for p in model.parameters)]
        return max(
            (
                _declare(ref.removeprefix("ref:"), types, declarations, visiting, False, refusals)
                for ref in refs
                if ref
            ),
            default=-1,
        )
    if model.kind in ("struct", "union", "enum"):
        if model.name:
            if needs_definition and refusals is not None:
                depth = _definition_of(key, model, types, declarations, visiting, refusals)
                if depth < 0:
                    return -1
                declarations.setdefault(f"typedef {model.kind} {model.name} {model.name};", depth + 1)
                return depth + 1
            declarations.setdefault(f"typedef {model.kind} {model.name} {model.name};", 0)
            return 0
        if needs_definition and refusals is not None:
            refusals.append(
                f"anonymous {model.kind} (used by value; needs a typedef name or the user's header)"
            )
        return -1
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
    # No tag to forward declare, so a pointer use needs the definition too.
    if target.kind in ("struct", "union") and not target.name:
        needs_definition = True
    # A tag is spelled ``struct x`` and needs no earlier declaration — unless
    # the use is by value, which needs the full definition emitted first.
    if target.kind in ("struct", "union", "enum"):
        if target.name:
            tag_depth = _declare(target_key, types, declarations, visiting, needs_definition, refusals)
            if tag_depth < 0:
                return -1
            if needs_definition:
                declarations.setdefault(f"typedef {target.kind} {target.name} {model.name};", tag_depth + 1)
                return tag_depth + 1
            declarations.setdefault(f"typedef {target.kind} {target.name} {model.name};", 0)
            return 0
        if target.kind == "enum" and target.enumerators:
            # No tag to forward declare, so a use through a pointer needs the definition too.
            body = ",\n".join(f"  {e.name} = {e.value}" for e in target.enumerators)
            # Without the attribute a packed enum is int-sized here and narrower in the unit.
            narrow = (target.underlying_type or "").endswith(("char", "short"))
            attribute = " __attribute__((packed))" if narrow else ""
            declarations.setdefault(f"typedef enum{attribute} {{\n{body}\n}} {model.name};", 0)
            return 0
        if needs_definition:
            if not target.members:
                if refusals is not None:
                    refusals.append(
                        f"typedef {model.name} (anonymous {target.kind}; no definition in the analysis model)"
                    )
                return -1
            if target.layout == "custom":
                if refusals is not None:
                    refusals.append(
                        f"typedef {model.name} (anonymous {target.kind}; the model cannot write its layout)"
                    )
                return -1
            member_refusals = refusals if refusals is not None else []
            built = _member_lines(target, types, declarations, visiting, member_refusals)
            if built is None:
                if refusals is not None:
                    refusals.append(
                        f"typedef {model.name} (anonymous {target.kind}; members not spellable from the model)"
                    )
                return -1
            lines, body_depth = built
            text = _record_text(f"typedef {target.kind}", lines, f" {model.name}", target.layout)
            declarations.setdefault(text, body_depth)
            return body_depth
        return -1
    if target.kind not in ("struct", "union", "enum"):
        depth = _declare(target_key, types, declarations, visiting, needs_definition, refusals) + 1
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


def _compiles_undeclared(c_type: str) -> bool:
    """Whether a spelling the model does not record is still valid C in a stub."""
    # Variadic tails, function pointers and arrays are not names to look up.
    if c_type.strip() == "..." or "(" in c_type or "[" in c_type:
        return True
    name = _base_spelling(c_type)
    if name.startswith(("struct ", "union ", "enum ")):
        return "*" in c_type  # a pointer to a tag declares the tag itself
    # shortcut: a leading underscore (``__int128``, ``_Float16``) is taken to be the compiler's own name.
    return all(word in _SCALAR_WORDS or word in ("void", "register") or word.startswith("_") for word in name.split())


def _required_type_declarations(
    signatures: tuple[FunctionSignature, ...],
    types: dict[str, TypeModel] | None,
) -> tuple[str, ...]:
    """Declarations and definitions for the types the signatures use (STB-030).

    A type used by value gets its full definition from the recorded model
    (members, enumerators, anonymous aggregates behind a typedef); a type
    used only through a pointer or array parameter gets the forward tag, or
    the definition where there is no tag (an anonymous struct or union).
    Anything the model cannot define is refused by name before anything is
    emitted — never C that does not compile.
    """
    if types is None:
        return ()
    refs: set[str] = set()
    for signature in signatures:
        for c_type, _name in signature.parameters:
            refs.add(c_type)
        refs.add(signature.return_type)
    declarations: dict[str, int] = {}
    refusals: list[str] = []
    for ref in sorted(refs):
        name = ref if ref.startswith("ref:") else _base_spelling(ref)
        for key in _candidate_keys(name):
            if key in types:
                _declare(
                    key,
                    types,
                    declarations,
                    needs_definition=_needs_definition(ref),
                    refusals=refusals,
                )
                break
        else:
            if not _compiles_undeclared(ref):
                refusals.append(f"{name} (not in the analysis model)")
    if refusals:
        raise UnsupportedByValueTypeError(
            "use(s) of type(s) the model cannot define; pass headers= "
            "or record the definitions in the analysis model: "
            + "; ".join(sorted(set(refusals)))
        )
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

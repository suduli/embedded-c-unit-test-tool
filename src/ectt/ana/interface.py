# implements: DSN-ANA-020
"""Function interface and global variable extraction for CMP-ANA.

Satisfies: TOOL-PAR-030, TOOL-PAR-050, TOOL-PAR-140, DSN-ANA-020.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Any

from clang.cindex import CursorKind, LinkageKind, StorageClass, TypeKind  # type: ignore[import-untyped]

from ectt.ana.callgraph import extract_calls
from ectt.ana.cfg import function_complexity
from ectt.ana.decisions import extract_function_decisions
from ectt.ana.errors import ExtractionRefusedError
from ectt.ana.frontend import normalize_path, resolve_source_location_path
from ectt.ana.model import (
    AnalysisUnit,
    ConstructOccurrenceModel,
    DecisionModel,
    FunctionModel,
    GlobalAccessModel,
    GlobalVariableModel,
    ParameterModel,
    ParsedTranslationUnit,
    PrototypeModel,
    SourceLocation,
    UnsupportedConstructModel,
)
from ectt.ana.types import TypeGraphBuilder

__all__ = [
    "extract_interfaces",
    "extract",
]

#: Parameter type kinds the function model cannot represent: a runtime-sized
#: array length has no place in the type graph, so a parameter of this kind is
#: recorded in the unit's unsupported-construct inventory (TOOL-PAR-140)
#: instead of being silently degraded. Both kinds are named by the existing
#: array handling in :func:`_determine_global_access`.
_VLA_TYPE_KINDS = (TypeKind.VARIABLEARRAY, TypeKind.DEPENDENTSIZEDARRAY)

#: In C a qualifier in an array declarator qualifies the elements, and
#: libclang reports it on the element type; the declaration record therefore
#: reads the qualifiers off the element for array-typed declarations.
_ARRAY_TYPE_KINDS = (TypeKind.CONSTANTARRAY, TypeKind.INCOMPLETEARRAY)


def _declaration_qualifiers(declaration_type: Any) -> tuple[bool, bool]:
    """The declared top-level (const, volatile) of a variable's type."""
    if declaration_type.kind in _ARRAY_TYPE_KINDS:
        declaration_type = declaration_type.element_type
    return declaration_type.is_const_qualified(), declaration_type.is_volatile_qualified()


def _record_unsupported(
    records: dict[str, UnsupportedConstructModel],
    kind: str,
    detail: str,
    location: SourceLocation,
    owner: str,
) -> None:
    """Tally one occurrence of an unsupported construct per kind (TOOL-PAR-140).

    ``count`` groups repeated occurrences of the same kind; ``detail`` and
    ``location`` keep the first occurrence, which follows the deterministic
    libclang walk order of the translation unit. Schema 1.5: every occurrence
    is recorded with its owner function and location, in walk order.
    """
    occurrence = ConstructOccurrenceModel(
        function=owner, detail=detail, location=location
    )
    existing = records.get(kind)
    if existing is None:
        records[kind] = UnsupportedConstructModel(
            kind=kind, count=1, detail=detail, location=location, occurrences=(occurrence,)
        )
    else:
        records[kind] = UnsupportedConstructModel(
            kind=kind,
            count=existing.count + 1,
            detail=existing.detail,
            location=existing.location,
            occurrences=(*existing.occurrences, occurrence),
        )


def _is_in_main_file(
    cursor_loc: Any,
    main_source_path: str,
    working_dir: str | Path | None = None,
) -> bool:
    """Determine whether a cursor's source location resides in the main translation unit file."""
    if cursor_loc is None or cursor_loc.file is None:
        return False
    loc_file = cursor_loc.file.name
    if not loc_file:
        return False

    norm_loc = normalize_path(loc_file, working_dir)
    norm_main = normalize_path(main_source_path, working_dir)
    if norm_loc == norm_main:
        return True

    # Check filename match or filesystem resolution
    try:
        p1 = Path(loc_file)
        p2 = Path(main_source_path)
        if not p1.is_absolute() and working_dir:
            p1 = Path(working_dir) / p1
        if not p2.is_absolute() and working_dir:
            p2 = Path(working_dir) / p2
        return p1.resolve() == p2.resolve()
    except (OSError, ValueError, RuntimeError):
        return False


def _is_global_or_file_static(cursor: Any) -> bool:
    """Check if a VAR_DECL represents a global or file-static variable."""
    if cursor.kind != CursorKind.VAR_DECL:
        return False
    sem_parent = cursor.semantic_parent
    tu_parent = sem_parent is not None and sem_parent.kind == CursorKind.TRANSLATION_UNIT
    linkage_ok = cursor.linkage in (LinkageKind.EXTERNAL, LinkageKind.INTERNAL, LinkageKind.UNIQUE_EXTERNAL)
    return tu_parent or (linkage_ok and (sem_parent is None or sem_parent.kind == CursorKind.TRANSLATION_UNIT))


def _determine_global_access(cursor: Any, ancestors: tuple[Any, ...], target_var: Any) -> str:
    """Determine the access mode ('r', 'w', 'rw') for a reference to a global variable."""
    # Check if target is an array decaying to a pointer in a function call
    if target_var.type.kind in (
        TypeKind.CONSTANTARRAY,
        TypeKind.INCOMPLETEARRAY,
        TypeKind.VARIABLEARRAY,
        TypeKind.DEPENDENTSIZEDARRAY,
    ):
        for a in reversed(ancestors):
            if a.kind == CursorKind.CALL_EXPR:
                return "rw"
            if a.kind in (CursorKind.COMPOUND_STMT, CursorKind.DECL_STMT):
                break

    # Ascend through transparent wrappers (casts, parens, struct field dot-access, array subscript)
    idx = len(ancestors) - 1
    curr = cursor
    while idx >= 0:
        parent = ancestors[idx]
        if parent.kind in (CursorKind.UNEXPOSED_EXPR, CursorKind.PAREN_EXPR):
            curr = parent
            idx -= 1
            continue
        if parent.kind == CursorKind.MEMBER_REF_EXPR:
            tokens = [t.spelling for t in parent.get_tokens()]
            if "." in tokens:
                curr = parent
                idx -= 1
                continue
        if parent.kind == CursorKind.ARRAY_SUBSCRIPT_EXPR:
            children = list(parent.get_children())
            if children and children[0] == curr:
                curr = parent
                idx -= 1
                continue
        break

    if idx >= 0:
        op_parent = ancestors[idx]
        children = list(op_parent.get_children())

        # Unary operators: &g (address taken -> rw), ++g / g++ / --g / g-- (rw)
        if op_parent.kind == CursorKind.UNARY_OPERATOR:
            toks = [t.spelling for t in op_parent.get_tokens()]
            if "&" in toks or "++" in toks or "--" in toks:
                return "rw"
            return "r"

        # Compound assignment: g += ... (LHS is rw, RHS is r)
        elif op_parent.kind == CursorKind.COMPOUND_ASSIGNMENT_OPERATOR:
            if children and children[0] == curr:
                return "rw"
            return "r"

        # Binary operator: g = ... (LHS is w, RHS is r)
        elif op_parent.kind == CursorKind.BINARY_OPERATOR:
            if len(children) >= 2:
                lhs = children[0]
                lhs_tokens = [t.spelling for t in lhs.get_tokens()]
                all_tokens = [t.spelling for t in op_parent.get_tokens()]
                if len(all_tokens) > len(lhs_tokens):
                    op = all_tokens[len(lhs_tokens)]
                    if op == "=" and lhs == curr:
                        return "w"
            return "r"

    return "r"


def _extract_globals(func_cursor: Any) -> tuple[GlobalAccessModel, ...]:
    """Identify all global and file-static variables read or written by a function."""
    accesses: dict[str, str] = {}

    def walk(cursor: Any, ancestors: tuple[Any, ...] = ()) -> None:
        if cursor.kind == CursorKind.DECL_REF_EXPR and cursor.referenced:
            target = cursor.referenced
            if _is_global_or_file_static(target):
                name = target.spelling
                if name:
                    acc = _determine_global_access(cursor, ancestors, target)
                    cur = accesses.get(name)
                    if cur is None:
                        accesses[name] = acc
                    elif cur == "rw" or acc == "rw" or cur != acc:
                        accesses[name] = "rw"

        for child in cursor.get_children():
            walk(child, (*ancestors, cursor))

    walk(func_cursor)

    # Deterministic sorting by variable name
    return tuple(
        GlobalAccessModel(name=name, access=accesses[name])
        for name in sorted(accesses.keys())
    )


def _extract_global_variables(
    tu_handle: Any,
    norm_source_path: str,
    working_directory: str | Path | None,
    include_dirs: Sequence[str | Path] | None,
    type_builder: TypeGraphBuilder,
) -> tuple[GlobalVariableModel, ...]:
    """Record the unit's global and file-static variables (schema 1.5, TOOL-PAR-050).

    Restricted to declarations in the main file, matching the unit boundary
    rule for functions. ``has_initializer`` is True only for a non-tentative
    definition that carries an initial value: libclang reports a tentative
    definition (``int g;``) as not a definition, and a ``TYPE_REF`` child is a
    type mention, not an initializer. Sorted by name then line.
    """
    recorded: list[GlobalVariableModel] = []
    for child in tu_handle.cursor.get_children():
        if not _is_global_or_file_static(child):
            continue
        if not _is_in_main_file(child.location, norm_source_path, working_directory):
            continue
        name = child.spelling
        if not name:
            continue
        if child.location and child.location.file:
            loc_file, origin = resolve_source_location_path(
                child.location.file.name,
                working_directory,
                include_dirs=include_dirs,
            )
        else:
            loc_file, origin = norm_source_path, "project"
        location = SourceLocation(file=loc_file, line=child.location.line, origin=origin)
        type_ref = type_builder.resolve_type(
            child.type,
            context=f"global_{name}",
            cursor=child,
        )
        if child.storage_class == StorageClass.STATIC:
            storage = "static"
        elif child.storage_class == StorageClass.EXTERN:
            storage = "extern"
        else:
            storage = "none"
        children = list(child.get_children())
        has_initializer = child.is_definition() and any(
            k.kind != CursorKind.TYPE_REF for k in children
        )
        is_const, is_volatile = _declaration_qualifiers(child.type)
        recorded.append(
            GlobalVariableModel(
                name=name,
                type=type_ref,
                has_initializer=has_initializer,
                storage_class=storage,
                location=location,
                # Top-level qualifiers of the declaration itself (element
                # qualifiers for arrays); the pointee's qualifiers ride in the
                # type graph (TypeModel.is_const).
                is_const=is_const,
                is_volatile=is_volatile,
            )
        )
    recorded.sort(key=lambda g: (g.name, g.location.line if g.location else 0))
    return tuple(recorded)


def _spelled(type_obj: Any) -> str | None:
    """``type_obj`` as a C type that can stand before a name, or None when it cannot."""
    if type_obj.kind in (TypeKind.CONSTANTARRAY, TypeKind.INCOMPLETEARRAY, TypeKind.VARIABLEARRAY):
        element = _spelled(type_obj.get_array_element_type())  # a parameter array is a pointer
        return None if element is None else f"{element} *"
    spelling = str(type_obj.spelling)
    return None if "(" in spelling or "[" in spelling else spelling


def _prototype(
    decl: Any,
    norm_source_path: str,
    working_directory: str | Path | None,
    include_dirs: Sequence[str | Path],
) -> PrototypeModel:
    """What a stub of the external callee ``decl`` has to look like."""
    header = None
    where = decl.location.file
    if where is not None and not _is_in_main_file(decl.location, norm_source_path, working_directory):
        path, origin = resolve_source_location_path(where.name, working_directory, include_dirs=include_dirs)
        header = Path(path).name if origin == "external" else path  # never a path of this machine
    unsupported = "variadic" if decl.type.kind == TypeKind.FUNCTIONPROTO and decl.type.is_function_variadic() else None
    result = _spelled(decl.result_type)
    parameters: list[tuple[str, str]] = []
    for index, argument in enumerate(decl.get_arguments()):
        spelled = _spelled(argument.type)
        if spelled is None:
            unsupported = unsupported or "function pointer or array of arrays in the signature"
        parameters.append((spelled or str(argument.type.spelling), argument.spelling or f"p{index}"))
    if result is None:
        unsupported = unsupported or "function pointer or array of arrays in the signature"
    return PrototypeModel(
        name=decl.spelling,
        return_type=result or str(decl.result_type.spelling),
        parameters=tuple(parameters),
        header=header,
        unsupported=unsupported,
    )


def extract_interfaces(
    parsed_tu: ParsedTranslationUnit,
    *,
    working_directory: str | Path | None = None,
    include_dirs: Sequence[str | Path] | None = None,
) -> AnalysisUnit:
    """Extract function signatures, transitive type closure, and global accesses.

    Refuses extraction with ExtractionRefusedError if parse status is 'failed'.
    Restricts extracted functions to definitions in the translation unit's main file.
    Transitively extracts all reachable user-defined types.

    Implements: TOOL-PAR-030, TOOL-PAR-040, TOOL-PAR-050, DSN-ANA-020.
    """
    if parsed_tu.is_failed or parsed_tu.status == "failed":
        raise ExtractionRefusedError(
            f"Cannot extract interface and types from failed translation unit '{parsed_tu.source_path}'",
            path=parsed_tu.source_path,
        )

    if parsed_tu.translation_unit is None:
        raise ExtractionRefusedError(
            f"Parsed translation unit has no libclang AST handle: '{parsed_tu.source_path}'",
            path=parsed_tu.source_path,
        )

    tu_handle = parsed_tu.translation_unit
    norm_source_path = parsed_tu.source_path

    if include_dirs is None:
        include_dirs = getattr(parsed_tu, "include_dirs", ())

    type_builder = TypeGraphBuilder(
        working_directory=working_directory,
        include_dirs=include_dirs,
    )

    functions: list[FunctionModel] = []
    decisions: list[DecisionModel] = []
    decisions_complete = True
    unsupported: dict[str, UnsupportedConstructModel] = {}
    prototypes: dict[str, PrototypeModel] = {}

    def record_prototype(decl: Any) -> None:
        if decl.spelling not in prototypes:
            prototypes[decl.spelling] = _prototype(decl, norm_source_path, working_directory, include_dirs or ())

    global_variables = _extract_global_variables(
        tu_handle, norm_source_path, working_directory, include_dirs, type_builder
    )

    for child in tu_handle.cursor.get_children():
        # Unit boundary: only functions defined in the main file of the TU
        if child.kind == CursorKind.FUNCTION_DECL and child.is_definition():
            if not _is_in_main_file(child.location, norm_source_path, working_directory):
                continue

            name = child.spelling
            linkage = "internal" if child.linkage == LinkageKind.INTERNAL else "external"
            storage_class = "static" if child.storage_class == StorageClass.STATIC else "none"

            if child.location and child.location.file:
                loc_file, origin = resolve_source_location_path(
                    child.location.file.name,
                    working_directory,
                    include_dirs=include_dirs,
                )
            else:
                loc_file, origin = norm_source_path, "project"
            location = SourceLocation(file=loc_file, line=child.location.line, origin=origin)

            # Return type
            return_type_ref = type_builder.resolve_type(
                child.result_type,
                context=f"{name}_return",
                cursor=child,
            )

            # TOOL-PAR-140: record constructs this extractor recognises as
            # unsupported. The variadic tail is not representable in the
            # parameter model (the loop below sees only named parameters), and
            # a runtime-sized array parameter cannot be expressed in the type
            # graph. The inventory makes both fail closed downstream instead
            # of disappearing into prose. ``location`` is the owning
            # definition; ``detail`` names the construct.
            if child.type.is_function_variadic():
                _record_unsupported(unsupported, "variadic_function", name, location, name)

            # Parameters
            parameters: list[ParameterModel] = []
            for p in child.get_arguments():
                p_name = p.spelling
                p_type_ref = type_builder.resolve_type(
                    p.type,
                    context=f"{name}_{p_name}" if p_name else name,
                    cursor=p,
                )
                direction = "in" if type_builder._is_certainly_in(p.type) else "unknown"
                parameters.append(
                    ParameterModel(
                        name=p_name,
                        type=p_type_ref,
                        direction=direction,
                        # Top-level qualifiers of the declared parameter type
                        # (schema 1.7); the pointee's ride in the type graph.
                        is_const=p.type.is_const_qualified(),
                        is_volatile=p.type.is_volatile_qualified(),
                    )
                )
                if p.type.kind in _VLA_TYPE_KINDS:
                    _record_unsupported(
                        unsupported,
                        "variable_length_array_parameter",
                        f"{name}.{p_name}" if p_name else name,
                        location,
                        name,
                    )

            # Globals and file-static variable accesses
            globals_accessed = _extract_globals(child)
            calls = extract_calls(
                child,
                lambda loc: _is_in_main_file(loc, norm_source_path, working_directory),
                record_prototype,
            )

            found, walked = extract_function_decisions(child, working_directory or parsed_tu.working_directory)
            decisions.extend(found)
            decisions_complete = decisions_complete and walked

            functions.append(
                FunctionModel(
                    name=name,
                    linkage=linkage,
                    storage_class=storage_class,
                    location=location,
                    return_type=return_type_ref,
                    parameters=tuple(parameters),
                    globals=globals_accessed,
                    calls=calls,
                    start_line=child.extent.start.line,
                    end_line=child.extent.end.line,
                    complexity=function_complexity(child, found) if walked else None,
                )
            )

    return AnalysisUnit(
        path=norm_source_path,
        status=parsed_tu.status,
        diagnostics=parsed_tu.diagnostics,
        functions=tuple(functions),
        types=dict(type_builder.types),
        unsupported_constructs=tuple(unsupported[k] for k in sorted(unsupported)),
        global_variables=global_variables,
        decisions=tuple(decisions),
        decisions_complete=decisions_complete,
        external_prototypes=tuple(prototypes[name] for name in sorted(prototypes)),
    )


# Alias matching ectt design conventions
extract = extract_interfaces

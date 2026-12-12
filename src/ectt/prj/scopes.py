# implements: DSN-GUI-030
"""Test scopes of a project: one authored file each, ``scopes/<name>.scope`` (SDD-003 section 2.1).

A scope is a named set of two or more source files treated together as the code under test
(TOOL-ING-120); everything they call outside the set is external. The files are written through the
project store (restricted YAML, atomic, never into user source), the same way environments are.
Only the shape is checked here; the classification of what the members call is ``ectt.ing.scopepreview``.

Satisfies: TOOL-UIX-080.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from ectt.prj.environments import _NAME_RE, _RESERVED_STEMS, EnvironmentRefusal
from ectt.prj.errors import (
    InvalidRelativePathError,
    ProjectConfinementError,
    ProjectError,
)
from ectt.prj.model import FileKind, dispatch_schema_version
from ectt.prj.paths import validate_project_path
from ectt.prj.project import Project

__all__ = ["SCOPE_DIR", "SCOPE_KIND", "Scope", "ScopeEntry", "create_scope", "list_scopes", "read_scope"]

SCOPE_DIR = "scopes"
_SUFFIX = ".scope"
_MAX_BYTES = 64 * 1024
_MAX_MEMBER_TEXT = 48 * 1024  # leaves room for the keys within _MAX_BYTES; checked on write as on read

SCOPE_KIND = FileKind(
    name="scope",
    file_pattern=f"*{_SUFFIX}",
    min_version=1,
    max_version=1,
    canonical_keys=("schema_version", "name", "members"),
)
_FIELDS = frozenset(SCOPE_KIND.canonical_keys)


@dataclass(frozen=True)
class Scope:
    name: str
    members: tuple[str, ...]


@dataclass(frozen=True)
class ScopeEntry:
    name: str
    scope: Scope | None
    problem: str = ""


def _refuse(message: str, reason: str, field: str = "name") -> EnvironmentRefusal:
    return EnvironmentRefusal(message, reason=reason, problems=[(field, reason)])


def _name_problem(name: str) -> str:
    if not isinstance(name, str) or _NAME_RE.fullmatch(name) is None or name.endswith((".", _SUFFIX)):
        return "invalid_scope_name"
    if name.split(".")[0].lower() in _RESERVED_STEMS:
        return "reserved_scope_name"
    return ""


def _path(project: Project, name: str, *, must_exist: bool) -> Path:
    """The file of ``name``; a symbolic link and a name whose exact spelling is not on disk are refused."""
    lexical = project.root / SCOPE_DIR / f"{name}{_SUFFIX}"
    if lexical.is_symlink():
        raise _refuse(f"scope file {name!r} is a symbolic link", "scope_is_symlink")
    if must_exist:
        directory = lexical.parent
        if not directory.is_dir() or not any(p.name == lexical.name for p in directory.iterdir()):
            raise _refuse(f"scope {name!r} does not exist", "unknown_scope")
    return project.resolve_path(f"{SCOPE_DIR}/{name}{_SUFFIX}")


def _problems(scope: Scope, project: Project) -> list[tuple[str, str]]:
    found: list[tuple[str, str]] = []
    if problem := _name_problem(scope.name):
        found.append(("name", problem))
    if len(scope.members) < 2:
        found.append(("members", "scope_too_small"))
    if sum(len(m) + 6 for m in scope.members) > _MAX_MEMBER_TEXT:
        found.append(("members", "scope_too_large"))
    seen: set[str] = set()
    roots = project.source_roots
    for member in scope.members:
        try:
            posix = validate_project_path(member)
        except (InvalidRelativePathError, ProjectConfinementError):
            found.append(("members", "invalid_member_path"))
            continue
        if posix.casefold() in seen:
            found.append(("members", "duplicate_member"))
        seen.add(posix.casefold())
        if roots and not any(posix == r or posix.startswith(r.rstrip("/") + "/") for r in roots):
            found.append(("members", "member_outside_source_roots"))
    return found


def create_scope(project: Project, scope: Scope) -> Scope:
    """Write a new scope, refusing one that exists, differs only in case, or is shaped wrongly."""
    found = _problems(scope, project)
    if found:
        listing = "; ".join(f"{field}: {reason}" for field, reason in found)
        raise EnvironmentRefusal(f"scope {scope.name!r} is not valid ({listing})", reason=found[0][1], problems=found)
    valid = Scope(scope.name, tuple(validate_project_path(m) for m in scope.members))
    _path(project, valid.name, must_exist=False)
    directory = project.resolve_path(SCOPE_DIR)
    if directory.is_dir():
        for existing in directory.glob(f"*{_SUFFIX}"):
            twin = existing.name[: -len(_SUFFIX)]
            if twin.lower() == valid.name.lower():
                reason = "scope_exists" if twin == valid.name else "scope_name_collision"
                raise _refuse(f"scope {valid.name!r} clashes with existing {twin!r}", reason)
    data = {"schema_version": "1", "name": valid.name, "members": list(valid.members)}
    project.save_file(f"{SCOPE_DIR}/{valid.name}{_SUFFIX}", data, kind=SCOPE_KIND)
    return valid


def read_scope(project: Project, name: str) -> Scope:
    """Load one scope, refusing a file that is malformed, too large, or of another version."""
    if problem := _name_problem(name):
        raise _refuse(f"scope name {name!r} is not valid", problem)
    path = _path(project, name, must_exist=True)
    if path.stat().st_size > _MAX_BYTES:
        raise _refuse(f"scope file {name!r} is larger than {_MAX_BYTES} bytes", "scope_too_large")
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        raise _refuse(f"scope file {name!r} is not UTF-8 text", "unreadable") from None
    data = project.adapter.load(text, path=path)
    dispatch_schema_version(data, SCOPE_KIND, file_path=path)
    unknown = sorted(set(data) - _FIELDS)
    if unknown:
        raise EnvironmentRefusal(
            f"scope {name!r} has unknown field(s): {', '.join(unknown)}",
            reason="unknown_field",
            problems=[(key, "unknown_field") for key in unknown],
        )
    if data.get("name") != name:
        raise _refuse(f"scope file {name!r} names itself {data.get('name')!r}", "name_mismatch")
    members = data.get("members", [])
    if not isinstance(members, list) or not all(isinstance(m, str) for m in members):
        raise _refuse(f"scope {name!r}: members must be a list of paths", "invalid_member_path", "members")
    scope = Scope(name, tuple(members))
    found = _problems(scope, project)
    if found:
        raise EnvironmentRefusal(f"scope {name!r} is not valid", reason=found[0][1], problems=found)
    return scope


def list_scopes(project: Project) -> list[ScopeEntry]:
    """Every ``*.scope`` file, sorted by name; an unusable one is an entry with its problem."""
    directory = project.resolve_path(SCOPE_DIR)
    if not directory.is_dir():
        return []
    entries: list[ScopeEntry] = []
    for path in sorted(directory.glob(f"*{_SUFFIX}"), key=lambda p: p.name):
        if not path.is_file() or path.is_symlink():
            continue
        name = path.name[: -len(_SUFFIX)]
        try:
            entries.append(ScopeEntry(name, read_scope(project, name)))
        except (ProjectError, UnicodeDecodeError) as exc:
            entries.append(ScopeEntry(name, None, getattr(exc, "reason", "unreadable")))
    return entries

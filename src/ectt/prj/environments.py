# implements: DSN-GUI-020, DSN-GUI-030, DSN-GUI-050
"""Environments of a project: one authored file each (SDD-003 section 2.1).

An environment says what is built and how: the source selection or test scope,
the toolchain, the target, the coverage kind and the test framework back-end
(TOOL-UIX-070). A project holds several, and a run can take a chosen subset
(TOOL-UIX-100). Files are ``environments/<name>.env`` in the restricted syntax
of ADR-002, written through the project store, so they are atomic, ordered
canonically and never touch user source.

Only the shape is checked here. Whether a source file or a scope exists is the
business of ``project-check`` and of the run, because the tree may be mid-edit.
The vocabulary below mirrors the toolchains of the link plan, the built-in
framework back-ends and the coverage kinds of ``coverage-run``; a drift test pins
the copies (``ectt.prj`` may not import those packages).

Satisfies: TOOL-UIX-060, TOOL-UIX-070, TOOL-UIX-100.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ectt.prj.errors import (
    InvalidRelativePathError,
    ProjectConfinementError,
    ProjectError,
)
from ectt.prj.model import FileKind, dispatch_schema_version
from ectt.prj.paths import validate_project_path
from ectt.prj.project import Project

__all__ = [
    "ENVIRONMENT_COVERAGE",
    "ENVIRONMENT_DIR",
    "ENVIRONMENT_FRAMEWORKS",
    "ENVIRONMENT_KIND",
    "ENVIRONMENT_TARGETS",
    "ENVIRONMENT_TOOLCHAINS",
    "Environment",
    "EnvironmentEntry",
    "EnvironmentRefusal",
    "create_environment",
    "delete_environment",
    "list_environments",
    "read_environment",
    "select_environments",
    "update_environment",
]

ENVIRONMENT_DIR = "environments"
_SUFFIX = ".env"

ENVIRONMENT_TOOLCHAINS = ("clang", "gcc", "msvc")
ENVIRONMENT_TARGETS = ("embedded", "host")
#: The highest kind collected; lower kinds are included.
ENVIRONMENT_COVERAGE = ("none", "line", "branch", "mcdc")
ENVIRONMENT_FRAMEWORKS = ("cmocka", "unity")

#: Same characters and length as a build directory name, so a name is always a valid
#: directory name; ``fullmatch`` because ``$`` would accept a trailing newline.
_NAME_RE = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,63}")
_RESERVED_STEMS = frozenset(
    {"con", "prn", "aux", "nul", *(f"com{i}" for i in range(1, 10)), *(f"lpt{i}" for i in range(1, 10))}
)

ENVIRONMENT_KIND = FileKind(
    name="environment",
    file_pattern=f"*{_SUFFIX}",
    min_version=1,
    max_version=1,
    canonical_keys=("schema_version", "name", "scope", "sources", "toolchain", "target", "coverage", "framework", "sanitize"),
    default_values={"coverage": "none"},
)
# Not registered in DEFAULT_KIND_REGISTRY: that matches by file suffix, and a project-root
# ``.env`` of someone's own would be parsed as an environment.

_FIELDS = frozenset(ENVIRONMENT_KIND.canonical_keys)


class EnvironmentRefusal(ProjectError):
    """One refusal naming every problem found, each as ``field: reason``."""

    def __init__(self, message: str, *, reason: str, problems: Sequence[tuple[str, str]] = ()) -> None:
        super().__init__(message, reason=reason)
        self.problems = tuple(problems)


@dataclass(frozen=True)
class Environment:
    name: str
    toolchain: str
    target: str
    framework: str
    coverage: str = "none"
    scope: str = ""
    sources: tuple[str, ...] = ()
    sanitize: bool = False  # build the host run with the address and undefined sanitizers

    def to_data(self) -> dict[str, Any]:
        data: dict[str, Any] = {
            "schema_version": "1",
            "name": self.name,
            "toolchain": self.toolchain,
            "target": self.target,
            "coverage": self.coverage,
            "framework": self.framework,
        }
        if self.scope:
            data["scope"] = self.scope
        if self.sources:
            data["sources"] = list(self.sources)
        if self.sanitize:
            data["sanitize"] = "true"  # the restricted syntax holds strings
        return data


@dataclass(frozen=True)
class EnvironmentEntry:
    """One file of ``environments/`` for a listing: usable, or the reason it is not."""

    name: str
    environment: Environment | None
    problem: str = ""


#: An environment file is a few hundred bytes; a larger one is refused before it is parsed.
_MAX_BYTES = 16 * 1024


def _relpath(name: str) -> str:
    return f"{ENVIRONMENT_DIR}/{name}{_SUFFIX}"


def _refuse(message: str, reason: str, field: str = "name") -> EnvironmentRefusal:
    return EnvironmentRefusal(message, reason=reason, problems=[(field, reason)])


def _checked_path(project: Project, name: str, *, must_exist: bool) -> Path:
    """The file of ``name``, refusing a symbolic link and, for an existing one, a name whose
    exact spelling is not on disk (a case-insensitive disk would otherwise let ``DEV`` reach ``dev``)."""
    lexical = project.root / ENVIRONMENT_DIR / f"{name}{_SUFFIX}"
    if lexical.is_symlink():
        raise _refuse(f"environment file {name!r} is a symbolic link", "environment_is_symlink")
    if must_exist:
        directory = lexical.parent
        if not directory.is_dir() or not any(p.name == lexical.name for p in directory.iterdir()):
            raise _refuse(f"environment {name!r} does not exist", "unknown_environment")
    return project.resolve_path(_relpath(name))


def _name_problem(name: str) -> str:
    if not isinstance(name, str) or _NAME_RE.fullmatch(name) is None:
        return "invalid_environment_name"
    if name.endswith((".", _SUFFIX)):
        return "invalid_environment_name"
    if name.split(".")[0].lower() in _RESERVED_STEMS:
        return "reserved_environment_name"
    return ""


def _problems(env: Environment, project: Project) -> list[tuple[str, str]]:
    found: list[tuple[str, str]] = []
    if problem := _name_problem(env.name):
        found.append(("name", problem))
    for field, value, allowed in (
        ("toolchain", env.toolchain, ENVIRONMENT_TOOLCHAINS),
        ("target", env.target, ENVIRONMENT_TARGETS),
        ("coverage", env.coverage, ENVIRONMENT_COVERAGE),
        ("framework", env.framework, ENVIRONMENT_FRAMEWORKS),
    ):
        if value not in allowed:
            found.append((field, f"unknown_{field}"))
    if env.sanitize and (env.toolchain, env.target) != ("gcc", "host"):
        found.append(("sanitize", "sanitize_needs_host_gcc"))
    if env.scope and env.sources:
        found.append(("scope", "source_selection_ambiguous"))
    elif not env.scope and not env.sources:
        found.append(("sources", "source_selection_missing"))
    if env.scope and _name_problem(env.scope):
        found.append(("scope", "invalid_scope_name"))
    seen: set[str] = set()
    roots = project.source_roots
    for source in env.sources:
        try:
            posix = validate_project_path(source)
        except (InvalidRelativePathError, ProjectConfinementError):
            found.append(("sources", "invalid_source_path"))
            continue
        if posix in seen:
            found.append(("sources", "duplicate_source"))
        seen.add(posix)
        if roots and not any(posix == r or posix.startswith(r.rstrip("/") + "/") for r in roots):
            found.append(("sources", "source_outside_source_roots"))
    return found


def _validated(env: Environment, project: Project) -> Environment:
    found = _problems(env, project)
    if found:
        listing = "; ".join(f"{field}: {reason}" for field, reason in found)
        raise EnvironmentRefusal(
            f"environment {env.name!r} is not valid ({listing})", reason=found[0][1], problems=found
        )
    return Environment(
        env.name, env.toolchain, env.target, env.framework, env.coverage, env.scope,
        tuple(validate_project_path(s) for s in env.sources), env.sanitize,
    )


def create_environment(project: Project, env: Environment) -> Environment:
    """Write a new environment; refuse one that exists (use ``update_environment``)."""
    valid = _validated(env, project)
    _checked_path(project, valid.name, must_exist=False)
    _refuse_case_twin(project, valid.name, allow_same=False)
    project.save_file(_relpath(valid.name), valid.to_data(), kind=ENVIRONMENT_KIND)
    return valid


def update_environment(project: Project, env: Environment, *, discard_comments: bool = False) -> Environment:
    """Replace an existing environment's definition; refuse one that does not exist."""
    valid = _validated(env, project)
    _checked_path(project, valid.name, must_exist=True)
    project.save_file(_relpath(valid.name), valid.to_data(), kind=ENVIRONMENT_KIND, discard_comments=discard_comments)
    return valid


def delete_environment(project: Project, name: str) -> None:
    """Remove the file only; the environment's build outputs are left where they are."""
    if problem := _name_problem(name):
        raise EnvironmentRefusal(f"environment name {name!r} is not valid", reason=problem, problems=[("name", problem)])
    _checked_path(project, name, must_exist=True)
    project.delete_file(_relpath(name))


def read_environment(project: Project, name: str) -> Environment:
    """Load one environment, refusing a file that is malformed or of another version."""
    if problem := _name_problem(name):
        raise EnvironmentRefusal(f"environment name {name!r} is not valid", reason=problem, problems=[("name", problem)])
    path = _checked_path(project, name, must_exist=True)
    if path.stat().st_size > _MAX_BYTES:
        raise _refuse(f"environment file {name!r} is larger than {_MAX_BYTES} bytes", "environment_too_large")
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        raise _refuse(f"environment file {name!r} is not UTF-8 text", "unreadable") from None
    data = project.adapter.load(text, path=path)
    dispatch_schema_version(data, ENVIRONMENT_KIND, file_path=path)
    unknown = sorted(set(data) - _FIELDS)
    if unknown:
        raise EnvironmentRefusal(
            f"environment {name!r} has unknown field(s): {', '.join(unknown)}",
            reason="unknown_field",
            problems=[(key, "unknown_field") for key in unknown],
        )
    if data.get("name") != name:
        raise EnvironmentRefusal(
            f"environment file {name!r} names itself {data.get('name')!r}",
            reason="name_mismatch",
            problems=[("name", "name_mismatch")],
        )
    sanitize = str(data.get("sanitize", "false"))
    if sanitize not in ("true", "false"):
        raise _refuse(f"environment {name!r}: sanitize must be true or false", "invalid_sanitize", "sanitize")
    sources = data.get("sources", [])
    if not isinstance(sources, list) or not all(isinstance(s, str) for s in sources):
        raise EnvironmentRefusal(
            f"environment {name!r}: sources must be a list of paths", reason="invalid_source_path", problems=[("sources", "invalid_source_path")]
        )
    env = Environment(
        name=name,
        toolchain=str(data.get("toolchain", "")),
        target=str(data.get("target", "")),
        framework=str(data.get("framework", "")),
        coverage=str(data.get("coverage", "none")),
        scope=str(data.get("scope", "")),
        sources=tuple(sources),
        sanitize=sanitize == "true",
    )
    return _validated(env, project)


def list_environments(project: Project) -> list[EnvironmentEntry]:
    """Every ``*.env`` file, sorted by name; a bad one is an entry with its problem, not an error."""
    directory = project.resolve_path(ENVIRONMENT_DIR)
    if not directory.is_dir():
        return []
    entries: list[EnvironmentEntry] = []
    for path in sorted(directory.glob(f"*{_SUFFIX}"), key=lambda p: p.name):
        if not path.is_file() or path.is_symlink():
            continue
        name = path.name[: -len(_SUFFIX)]
        try:
            entries.append(EnvironmentEntry(name, read_environment(project, name)))
        except (ProjectError, UnicodeDecodeError) as exc:
            entries.append(EnvironmentEntry(name, None, getattr(exc, "reason", "unreadable")))
    return entries


def select_environments(project: Project, names: Sequence[str]) -> list[Environment]:
    """The named environments sorted by name, or a refusal naming every bad one (UIX-100)."""
    if not names:
        raise EnvironmentRefusal("no environment was selected", reason="empty_selection", problems=[("names", "empty_selection")])
    problems: list[tuple[str, str]] = []
    chosen: list[Environment] = []
    for name in sorted(set(names)):
        try:
            chosen.append(read_environment(project, name))
        except (ProjectError, UnicodeDecodeError) as exc:
            problems.append((name, getattr(exc, "reason", "unreadable")))
    if len(set(names)) != len(names):
        problems.append(("names", "duplicate_selection"))
    if problems:
        listing = "; ".join(f"{field}: {reason}" for field, reason in problems)
        raise EnvironmentRefusal(f"selection refused ({listing})", reason=problems[0][1], problems=problems)
    return chosen


def _refuse_case_twin(project: Project, name: str, *, allow_same: bool) -> None:
    directory: Path = project.resolve_path(ENVIRONMENT_DIR)
    if not directory.is_dir():
        return
    for path in directory.glob(f"*{_SUFFIX}"):
        existing = path.name[: -len(_SUFFIX)]
        if existing.lower() == name.lower() and not (allow_same and existing == name):
            reason = "environment_exists" if existing == name else "environment_name_collision"
            raise EnvironmentRefusal(
                f"environment {name!r} clashes with existing {existing!r}", reason=reason, problems=[("name", reason)]
            )

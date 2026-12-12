"""Commands over test scopes: ``scope-preview``, ``scope-create`` and ``scope-list``.

Satisfies: TOOL-UIX-080, TOOL-ING-140, TOOL-ING-180.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict
from typing import TextIO

from ectt.ana.persist import read_analysis_model
from ectt.cli.errors import CliError
from ectt.cli.exit_codes import EXIT_SUCCESS
from ectt.core.determinism import canonical_json
from ectt.core.text import message as text_for
from ectt.ing.scopepreview import preview_scope
from ectt.prj.errors import InvalidRelativePathError, ProjectConfinementError
from ectt.prj.paths import validate_project_path
from ectt.prj.project import Project
from ectt.prj.scopes import Scope, create_scope, list_scopes

__all__ = ["HANDLERS"]


def _members(text: str | None) -> tuple[str, ...]:
    try:
        data = json.loads(text) if text else None
    except json.JSONDecodeError:
        data = None
    if not isinstance(data, list) or not all(isinstance(item, str) and item for item in data):
        raise CliError(text_for("cli.build_run.must_be_a_json_list", option="--members"), reason="invalid_json_list")
    return tuple(data)


def _normalised(members: tuple[str, ...]) -> tuple[str, ...]:
    """The members as POSIX project-relative paths, so ``src\\a.c`` and ``./src/a.c`` name ``src/a.c``."""
    normalised: list[str] = []
    for member in members:
        try:
            posix = validate_project_path(member)
        except (InvalidRelativePathError, ProjectConfinementError):
            raise CliError(text_for("cli.scope.invalid_member", member=member), reason="invalid_member_path") from None
        if posix.casefold() in {m.casefold() for m in normalised}:
            raise CliError(text_for("cli.scope.duplicate_member", member=member), reason="duplicate_member")
        normalised.append(posix)
    return tuple(normalised)


def run_scope_preview_command(args: argparse.Namespace, stdout: TextIO) -> int:
    """Print what the chosen units would link, what they would need stubbed, and their conflicts."""
    model = read_analysis_model(args.analysis)
    members = _normalised(_members(args.members))
    preview = preview_scope(model, members)
    stdout.write(
        canonical_json(
            {
                "too_small": len(members) < 2,
                "available": sorted(unit.path for unit in model.units if unit.status != "failed"),
                "failed": sorted(unit.path for unit in model.units if unit.status == "failed"),
                "members": list(preview.members),
                "unanalysed": list(preview.unanalysed),
                "intra_scope": [{"callee": callee, "callers": list(callers)} for callee, callers in preview.intra_scope],
                "external": [asdict(stub) | {"callers": list(stub.callers)} for stub in preview.external],
                "library": list(preview.library),
                "indirect_calls": preview.indirect_calls,
                "conflicts": [asdict(c) | {"members": list(c.members)} for c in preview.conflicts],
            }
        )
    )
    return EXIT_SUCCESS


def run_scope_create_command(args: argparse.Namespace, stdout: TextIO) -> int:
    scope = create_scope(Project.open(args.root), Scope(args.name, _members(args.members)))
    stdout.write(canonical_json({"name": scope.name, "members": list(scope.members)}))
    return EXIT_SUCCESS


def run_scope_list_command(args: argparse.Namespace, stdout: TextIO) -> int:
    entries = [
        {"name": e.name, "problem": e.problem, "members": list(e.scope.members) if e.scope else None}
        for e in list_scopes(Project.open(args.root))
    ]
    stdout.write(canonical_json({"scopes": entries}))
    return EXIT_SUCCESS


HANDLERS = {
    "scope-preview": run_scope_preview_command,
    "scope-create": run_scope_create_command,
    "scope-list": run_scope_list_command,
}

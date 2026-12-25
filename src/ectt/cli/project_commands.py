"""Commands over a project store.

``project-check`` reports stored references that no longer resolve
(TOOL-PRJ-090).

``project-create`` and ``project-show`` make and read a project; the ``environment-*`` commands
manage the environments of one (TOOL-UIX-060, -070, -100), so the desktop application has no
capability the command line lacks.

Satisfies: TOOL-PRJ-090, TOOL-CIC-010, TOOL-UIX-060, TOOL-UIX-070, TOOL-UIX-100.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict
from typing import TextIO

from ectt.cli.errors import CliError
from ectt.cli.exit_codes import EXIT_SUCCESS, EXIT_TOOL_ERROR
from ectt.core.determinism import canonical_json
from ectt.core.text import message as text_for
from ectt.prj.environments import (
    Environment,
    create_environment,
    delete_environment,
    list_environments,
    select_environments,
    update_environment,
)
from ectt.prj.project import Project

__all__ = [
    "HANDLERS",
    "run_project_check_command",
]


def run_project_check_command(args: argparse.Namespace, stdout: TextIO) -> int:
    """Print the dangling references; fail when a required one is among them."""
    found = Project.open(args.root).dangling_references()
    stdout.write(canonical_json({"dangling_references": [asdict(reference) for reference in found]}))
    return EXIT_TOOL_ERROR if any(reference.required for reference in found) else EXIT_SUCCESS


def _json_list(text: str | None, option: str) -> tuple[str, ...]:
    if not text:
        return ()
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        data = None
    if not isinstance(data, list) or not all(isinstance(item, str) and item for item in data):
        raise CliError(text_for("cli.build_run.must_be_a_json_list", option=option), reason="invalid_json_list")
    return tuple(data)


def run_project_create_command(args: argparse.Namespace, stdout: TextIO) -> int:
    """Create ``ectt.project`` in a directory; an existing project is refused."""
    project = Project.create(
        args.root,
        name=args.name or None,
        source_roots=_json_list(args.source_roots, "--source-roots"),
        output_root=args.output_root or None,
    )
    stdout.write(canonical_json(_project_view(project)))
    return EXIT_SUCCESS


def run_project_show_command(args: argparse.Namespace, stdout: TextIO) -> int:
    """Print the manifest of the project at ``--root``."""
    stdout.write(canonical_json(_project_view(Project.open(args.root))))
    return EXIT_SUCCESS


def _project_view(project: Project) -> dict[str, object]:
    return {
        "name": project.name,
        "root": str(project.root),
        "source_roots": list(project.source_roots),
        "output_root": project.output_root or "",
    }


def _environment_from(args: argparse.Namespace) -> Environment:
    return Environment(
        name=args.name,
        toolchain=args.toolchain or "",
        target=args.target or "",
        framework=args.framework or "",
        coverage=args.coverage or "none",
        scope=args.scope or "",
        sources=_json_list(args.sources, "--sources"),
        sanitize=args.sanitize,
    )


def run_environment_create_command(args: argparse.Namespace, stdout: TextIO) -> int:
    stdout.write(canonical_json(asdict(create_environment(Project.open(args.root), _environment_from(args)))))
    return EXIT_SUCCESS


def run_environment_update_command(args: argparse.Namespace, stdout: TextIO) -> int:
    env = update_environment(Project.open(args.root), _environment_from(args), discard_comments=args.discard_comments)
    stdout.write(canonical_json(asdict(env)))
    return EXIT_SUCCESS


def run_environment_delete_command(args: argparse.Namespace, stdout: TextIO) -> int:
    delete_environment(Project.open(args.root), args.name)
    stdout.write(canonical_json({"deleted": args.name}))
    return EXIT_SUCCESS


def run_environment_list_command(args: argparse.Namespace, stdout: TextIO) -> int:
    """List every environment (a bad file is an entry with its problem); with ``--names``, select
    those and refuse the whole selection if any is unusable (TOOL-UIX-100)."""
    project = Project.open(args.root)
    if args.names is not None:
        selected = select_environments(project, _json_list(args.names, "--names"))
        stdout.write(canonical_json({"environments": [asdict(env) for env in selected]}))
        return EXIT_SUCCESS
    entries = [
        {"name": e.name, "problem": e.problem, "environment": asdict(e.environment) if e.environment else None}
        for e in list_environments(project)
    ]
    stdout.write(canonical_json({"environments": entries}))
    return EXIT_SUCCESS


HANDLERS = {
    "project-check": run_project_check_command,
    "project-create": run_project_create_command,
    "project-show": run_project_show_command,
    "environment-create": run_environment_create_command,
    "environment-update": run_environment_update_command,
    "environment-delete": run_environment_delete_command,
    "environment-list": run_environment_list_command,
}

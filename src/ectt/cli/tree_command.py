"""``project-tree``: the project's tree with aggregated status, as JSON.

Satisfies: TOOL-UIX-110, TOOL-UIX-120, TOOL-UIX-130, TOOL-UIX-140.
"""

from __future__ import annotations

import argparse
from typing import TextIO

from ectt.ana.persist import read_analysis_model
from ectt.cli.errors import CliError
from ectt.cli.exit_codes import EXIT_SUCCESS
from ectt.core.determinism import canonical_json
from ectt.core.text import message as text_for
from ectt.prj.project import Project
from ectt.rep.tree import OUTCOMES, build_tree, filter_tree, find_node

__all__ = ["HANDLERS", "STATUS_FILTERS"]

STATUS_FILTERS: tuple[str, ...] = (*OUTCOMES, "stale", "untested")


def run_project_tree_command(args: argparse.Namespace, stdout: TextIO) -> int:
    """Print the tree of the project at ``--root``, optionally one node of it, filtered."""
    status = args.status or ""
    if status and status not in STATUS_FILTERS:
        raise CliError(
            text_for("cli.tree.unknown_status", status=status, allowed=", ".join(STATUS_FILTERS)),
            reason="unknown_status",
        )
    below = args.coverage_below
    if below is not None and not 0 <= below <= 100:  # also refuses nan
        raise CliError(text_for("cli.tree.coverage_out_of_range"), reason="invalid_threshold")
    model = read_analysis_model(args.analysis) if args.analysis else None
    root, problems = build_tree(Project.open(args.root), model)
    node = root
    if args.node:
        found = find_node(root, args.node)
        if found is None:
            raise CliError(text_for("cli.tree.no_such_node", node=args.node), reason="unknown_node")
        node = found
    pruned = filter_tree(node, match=args.match or "", status=status, coverage_below=below)
    stdout.write(
        canonical_json({"tree": pruned.to_dict() if pruned is not None else None, "problems": problems})
    )
    return EXIT_SUCCESS


HANDLERS = {"project-tree": run_project_tree_command}

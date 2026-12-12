"""Which folders an output root must stay clear of.

SDD-003 §2: an output root nested in the project (the default ``build/ectt``) is a separately
classified subtree. Below a project's declared output root, the protected folders are the
project's source roots and the folders of the files being built, not the whole project.
Anywhere else the caller's own rule applies unchanged.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from ectt.core.errors import EcttError
from ectt.prj.errors import ProjectRootNotFoundError
from ectt.prj.project import Project
from ectt.rep.tree import output_root_of

__all__ = ["protected_roots"]

#: Folders of the project tree that hold authored state (SDD-003 §2.1).
_AUTHORED = frozenset(
    {"environments", "scopes", "tests", "fragments", "audit", "coverage", "requirements",
     "toolchains", "link-plans", "archive"}
)


def protected_roots(output: Path, otherwise: Path, files: Sequence[Path]) -> list[Path]:
    """The source roots to give :class:`~ectt.core.fs.OutputRoot` for ``output``."""
    target = output.resolve()
    try:
        project = Project.find(target.parent)
        out = output_root_of(project)
        # An output root that is the project, or lies with its authored state, separates nothing.
        if out == project.root or out.relative_to(project.root).parts[0].casefold() in _AUTHORED:
            return [otherwise]
        if target == out or not target.is_relative_to(out):
            return [otherwise]
        roots = [project.resolve_path(source) for source in project.source_roots]
    except (ProjectRootNotFoundError, EcttError, OSError, ValueError):
        return [otherwise]
    folders = {f.resolve().parent for f in files} - {project.root}
    return [*roots, *sorted(folders)]

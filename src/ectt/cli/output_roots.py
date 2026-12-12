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


def protected_roots(output: Path, otherwise: Path, files: Sequence[Path]) -> list[Path]:
    """The source roots to give :class:`~ectt.core.fs.OutputRoot` for ``output``."""
    target = output.resolve()
    try:
        project = Project.find(target.parent)
        if target == output_root_of(project) or not target.is_relative_to(output_root_of(project)):
            return [otherwise]
        roots = [project.resolve_path(source) for source in project.source_roots]
    except (ProjectRootNotFoundError, EcttError, OSError, UnicodeDecodeError):
        return [otherwise]
    folders = {f.resolve().parent for f in files} - {project.root}
    return [*roots, *sorted(folders)]

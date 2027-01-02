"""The sources of a plain folder, for a project that has no compilation database.

Satisfies: TOOL-ING-060, TOOL-UIX-030.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

from ectt.ing.compdb_adapter import parse_compdb
from ectt.ing.errors import IngestionError
from ectt.ing.model import CompilationDatabase

__all__ = ["NoSourcesError", "folder_database"]

#: Folders that hold what a build made, not what a person wrote.
_BUILT = ("build", "cmake-build-", "node_modules", "__pycache__")


class NoSourcesError(IngestionError):
    """The folder holds no ``.c`` file."""


def folder_database(root: Path) -> CompilationDatabase:
    """Every ``.c`` file under ``root``, compiled with each folder that holds a header as an include folder."""
    sources: list[str] = []
    includes: list[str] = []
    for folder, names, files in os.walk(root):
        names[:] = sorted(n for n in names if not n.startswith((".", *_BUILT)))
        here = Path(folder).relative_to(root)
        sources += [(here / name).as_posix() for name in sorted(files) if name.endswith(".c")]
        if any(name.endswith(".h") for name in files):
            includes.append(f"-I{here.as_posix()}")
    if not sources:
        raise NoSourcesError(f"no .c file in '{root}' or its subfolders", path=root, reason="no_c_sources")
    entries = [
        {"directory": str(root), "file": source, "arguments": ["gcc", *includes, "-c", source]} for source in sources
    ]
    return parse_compdb(json.dumps(entries), project_root=root)

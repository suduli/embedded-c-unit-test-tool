# implements: DSN-ANA-070
"""Per-file analysis cache.

An entry is used only when nothing that went into the unit has changed: the source, every file
it included, the header file names in its include directories, the compiler arguments, and the
versions of libclang, the model schema and the tool. A unit that failed is never stored.

Known limit: a header that appears earlier on an include path given only through the environment
(``CPATH``) is not noticed.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Sequence
from pathlib import Path

from ectt.ana.model import AnalysisUnit
from ectt.core.determinism import canonical_json_bytes
from ectt.core.errors import EcttError
from ectt.core.fs import OutputRoot

__all__ = ["AnalysisCache"]

_FOLDER = "cache"
_HEADER_SUFFIXES = (".h", ".inc", ".def")


class AnalysisCache:
    """Entries under ``<output>/cache``, one file per source and argument set."""

    def __init__(self, output: OutputRoot, root: Path, versions: Sequence[str]) -> None:
        self._output = output
        self._root = root
        self._versions = list(versions)
        self._digests: dict[str, str] = {}
        self._layouts: dict[str, str] = {}
        self.warnings: list[str] = []

    def _digest(self, path: str) -> str:
        if path not in self._digests:
            try:
                data = (self._root / path).read_bytes()
            except OSError:
                return ""
            self._digests[path] = hashlib.sha256(data).hexdigest()
        return self._digests[path]

    def _layout(self, directory: str) -> str:
        """Digest of the header names in a directory: a new header can shadow an included one."""
        if directory not in self._layouts:
            base = self._root / directory
            names = sorted(
                p.relative_to(base).as_posix()
                for p in base.rglob("*")
                if p.suffix.lower() in _HEADER_SUFFIXES
            )
            self._layouts[directory] = hashlib.sha256("\n".join(names).encode("utf-8")).hexdigest()
        return self._layouts[directory]

    def _name(self, source: str, key: Sequence[object]) -> str:
        material = canonical_json_bytes([self._versions, source, list(key)])
        return f"{_FOLDER}/{hashlib.sha256(material).hexdigest()}.json"

    def load(self, source: str, key: Sequence[object]) -> AnalysisUnit | None:
        """The stored unit, or ``None`` when there is none or anything it depends on changed."""
        path = self._output.root / self._name(source, key)
        if not path.is_file():
            return None
        try:
            entry = json.loads(path.read_text(encoding="utf-8"))
            current = all(self._digest(name) == digest for name, digest in entry["files"].items()) and all(
                self._layout(name) == digest for name, digest in entry["directories"].items()
            )
            return AnalysisUnit.from_dict(entry["unit"]) if current else None
        except (OSError, ValueError, KeyError, TypeError, AttributeError, EcttError):
            self.warnings.append(f"ignored an unreadable analysis cache entry for {source}")
            return None

    def store(
        self,
        source: str,
        key: Sequence[object],
        unit: AnalysisUnit,
        files: Sequence[str],
        directories: Sequence[str],
    ) -> None:
        if unit.status != "parsed":
            return
        entry = {
            "files": {name: self._digest(name) for name in {source, *files}},
            "directories": {name: self._layout(name) for name in set(directories)},
            "unit": unit.to_dict(),
        }
        self._output.write_bytes(self._name(source, key), canonical_json_bytes(entry))

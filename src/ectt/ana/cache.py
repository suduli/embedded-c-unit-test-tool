# implements: DSN-ANA-070
"""Per-file analysis cache.

An entry is used only when nothing that went into the unit has changed: the source, every file
it included, the header file names in its include directories, the compiler arguments, and the
versions of libclang, the model schema and the tool. A unit that failed is never stored.

A unit is not stored when something it depends on was modified after its parse began.

Known limit: a new header that shadows another is not noticed in include directories outside the
project root, or on a path given only through the environment (``CPATH``).
"""

from __future__ import annotations

import hashlib
import json
import os
from collections.abc import Sequence
from pathlib import Path

from ectt.ana.model import AnalysisUnit
from ectt.core.determinism import canonical_json_bytes
from ectt.core.errors import EcttError
from ectt.core.fs import MARKER_FILENAME, OutputRoot

__all__ = ["AnalysisCache"]

_FOLDER = "cache"
_HEADER_SUFFIXES = (".h", ".inc", ".def")
#: File times come from a coarser clock than ``time.time_ns`` (up to 16 ms on Windows).
_CLOCK_SLACK_NS = 20_000_000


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
            names: list[str] = []
            for folder, subfolders, files in os.walk(base):
                # The tool's own output (generated headers) is never a shadowing candidate.
                subfolders[:] = [s for s in subfolders if not (Path(folder, s) / MARKER_FILENAME).is_file()]
                names.extend(
                    Path(folder, f).relative_to(base).as_posix()
                    for f in files
                    if Path(f).suffix.lower() in _HEADER_SUFFIXES
                )
            names.sort()
            self._layouts[directory] = hashlib.sha256("\n".join(names).encode("utf-8")).hexdigest()
        return self._layouts[directory]

    def _modified_since(self, path: str, since: int) -> bool:
        try:
            return (self._root / path).stat().st_mtime_ns >= since - _CLOCK_SLACK_NS
        except OSError:
            return True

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
        parse_started: int,
    ) -> None:
        """Keep the unit, unless it failed or an input changed after ``parse_started`` (ns)."""
        if unit.status != "parsed":
            return
        if any(self._modified_since(name, parse_started) for name in {source, *files, *directories}):
            return
        entry = {
            "files": {name: self._digest(name) for name in {source, *files}},
            "directories": {name: self._layout(name) for name in set(directories)},
            "unit": unit.to_dict(),
        }
        self._output.write_bytes(self._name(source, key), canonical_json_bytes(entry))

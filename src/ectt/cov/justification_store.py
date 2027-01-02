# implements: TOOL-COV-140, TOOL-COV-150, TOOL-UIX-290
"""The project's coverage-by-analysis records: ``coverage/justifications.yaml`` (SDD-003 section 2.1).

One authored file, written through the project store (restricted YAML, atomic, comments never silently
lost). No file means no justifications; a file that cannot be read as written here is an error, never an
empty list, and it is not overwritten.
"""

from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Any

from ectt.cov.errors import CoverageError
from ectt.cov.justification import Justification
from ectt.prj.errors import InvalidRelativePathError, ProjectConfinementError
from ectt.prj.model import FileKind, dispatch_schema_version
from ectt.prj.paths import validate_project_path
from ectt.prj.project import Project

__all__ = [
    "STORE",
    "add_justification",
    "content_digest",
    "justification_id",
    "load_justifications",
    "source_digest",
]

STORE = "coverage/justifications.yaml"

JUSTIFICATION_KIND = FileKind(
    name="justifications",
    file_pattern="justifications.yaml",
    min_version=1,
    max_version=1,
    canonical_keys=("schema_version", "justifications"),
)

_FIELDS = frozenset(
    {"id", "file", "start_line", "end_line", "author", "date", "rationale", "source_digest"}
)
_CONDITION_FIELDS = frozenset({"condition", "expression", "function"})
_NUMBER = re.compile(r"^\d{1,9}$")


def content_digest(path: Path) -> str:
    """One file's digest, over the bytes with line endings as ``\\n``.

    The same as ``compute_source_digest`` for UTF-8 text, and still exact for a source that is not UTF-8.
    """
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n").replace(b"\r", b"\n")).hexdigest()


def source_digest(project: Project, file: str) -> str | None:
    """``content_digest`` of a file a build read, or None when there is no such file.

    Named as ``inputs.json`` names it: below the project root, or in full when a flag led outside it.
    """
    path = project.root / file
    return content_digest(path) if path.is_file() else None


def justification_id(file: str, line: int, condition: int | None, expression: str, digest: str) -> str:
    """The same construct of the same build always has the same id, so it is recorded once."""
    key = "\0".join((file, str(line), "" if condition is None else str(condition), expression, digest))
    return "J-" + hashlib.sha256(key.encode("utf-8")).hexdigest()[:12]


def _malformed(problem: str) -> CoverageError:
    return CoverageError(f"{STORE}: {problem}", reason="malformed_justification_store")


def _record(entry: Any, number: int) -> Justification:
    what = f"justification {number}"
    if not isinstance(entry, dict) or not all(isinstance(value, str) for value in entry.values()):
        raise _malformed(f"{what} is not a map of texts")
    keys = set(entry)
    if keys not in (_FIELDS, _FIELDS | _CONDITION_FIELDS):
        raise _malformed(f"{what} has the wrong fields: {', '.join(sorted(map(str, keys)))}")
    values: dict[str, Any] = dict(entry)
    for name in ("start_line", "end_line", "condition"):
        if name in values:
            if not _NUMBER.match(values[name]):
                raise _malformed(f"{what}: {name} is not a number")
            values[name] = int(values[name])
    try:
        validate_project_path(values["file"])
        return Justification(**values)
    except (CoverageError, InvalidRelativePathError, ProjectConfinementError) as exc:
        raise _malformed(f"{what}: {exc}") from exc


def load_justifications(project: Project) -> tuple[Justification, ...]:
    """Every recorded justification in the order written; none when the project has no store."""
    path = project.resolve_path(STORE)
    if not path.exists():
        return ()
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise _malformed(f"cannot be read: {exc}") from exc
    try:
        data = project.adapter.load(text, path=path)
        dispatch_schema_version(data, JUSTIFICATION_KIND, file_path=path)
    except Exception as exc:
        raise _malformed(str(exc)) from exc
    entries = data.get("justifications")
    if set(data) != {"schema_version", "justifications"} or not isinstance(entries, list):
        raise _malformed("expected schema_version and a list of justifications, and nothing else")
    records = tuple(_record(entry, number) for number, entry in enumerate(entries, start=1))
    if len({record.id for record in records}) != len(records):
        raise _malformed("two justifications have the same id")
    return records


def add_justification(project: Project, justification: Justification) -> None:
    """Append one record, atomically; the same id is refused."""
    records = load_justifications(project)
    if any(record.id == justification.id for record in records):
        raise CoverageError("this construct is already justified", reason="already_justified")
    written = [
        {name: str(value) for name, value in record.to_dict().items()} for record in (*records, justification)
    ]
    project.save_file(STORE, {"schema_version": "1", "justifications": written}, kind=JUSTIFICATION_KIND)

# implements: TOOL-UIX-200
"""Read and write a C file for the editor without changing anything the person did not. No Qt here.

The editor holds LF text. The file's encoding (UTF-8, with or without a signature, else Latin-1, which
keeps every byte) and its line ending are remembered and put back on the way out.
"""

from __future__ import annotations

import codecs
import os
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path

from ectt.core.fs import replace_file

__all__ = ["LIMIT", "SourceFile", "encode", "read_source", "write_source"]

#: A larger file is not a test file; reading it would hold up the window.
LIMIT = 2_000_000


@dataclass(frozen=True)
class SourceFile:
    text: str  # with LF line endings
    encoding: str
    eol: str
    data: bytes  # what was on disk, to see whether someone else has written since
    mixed: bool = False  # more than one kind of line ending: saving could not keep them


def read_source(path: Path) -> tuple[SourceFile | None, str]:
    """``(file, "")``, or ``(None, why)``: "missing", "large", "binary" or the system's own message."""
    try:
        if not path.is_file():
            return None, "missing"
        if path.stat().st_size > LIMIT:
            return None, "large"
        data = path.read_bytes()
    except OSError as exc:
        return None, str(exc)
    if b"\0" in data:
        return None, "binary"
    encoding = "utf-8-sig" if data.startswith(codecs.BOM_UTF8) else "utf-8"
    try:
        text = data.decode(encoding)
    except UnicodeDecodeError:
        encoding = "latin-1"
        text = data.decode(encoding)
    crlf = text.count("\r\n")
    counts = {"\r\n": crlf, "\n": text.count("\n") - crlf, "\r": text.count("\r") - crlf}
    used = [eol for eol, count in counts.items() if count]
    eol = max(counts, key=counts.__getitem__) if used else "\n"
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    return SourceFile(text, encoding, eol, data, len(used) > 1), ""


def encode(text: str, encoding: str, eol: str) -> bytes:
    """The bytes to write; ``UnicodeEncodeError`` when the encoding cannot hold a character."""
    return text.replace("\n", eol).encode(encoding)


def write_source(path: Path, data: bytes) -> None:
    """Write through a temporary file beside the target, so a failure leaves the old file whole."""
    target = Path(os.path.realpath(path))  # write through a link, not over it
    handle, temporary = tempfile.mkstemp(dir=target.parent, prefix=".ectt-", suffix=".tmp")
    try:
        with os.fdopen(handle, "wb") as out:
            out.write(data)
        if target.exists():
            shutil.copymode(target, temporary)
        replace_file(temporary, target)
    finally:
        Path(temporary).unlink(missing_ok=True)

"""Error classes for ectt build orchestration.

Satisfies: TOOL-EXE-080.
"""

from __future__ import annotations

from pathlib import Path
from typing import ClassVar

from ectt.core.fs import CoreError

__all__ = [
    "BldError",
    "DuplicateArtifactError",
    "InvalidArtifactSpecError",
    "InvalidSanitizerModeError",
    "McdcVersionRequiredError",
]


class BldError(CoreError):
    """Base exception for ectt build operations."""

    category: ClassVar[str] = "build"

    def __init__(
        self,
        message: str,
        *,
        reason: str = "build_error",
        path: Path | str | None = None,
    ) -> None:
        super().__init__(message, reason=reason, path=path)


class DuplicateArtifactError(BldError):
    """Raised when two requested artifacts claim the same output path."""

    def __init__(
        self,
        message: str,
        *,
        reason: str = "duplicate_artifact",
        path: Path | str | None = None,
    ) -> None:
        super().__init__(message, reason=reason, path=path)


class InvalidArtifactSpecError(BldError):
    """Raised when an artifact specification is malformed."""

    def __init__(
        self,
        message: str,
        *,
        reason: str = "invalid_artifact_spec",
        path: Path | str | None = None,
    ) -> None:
        super().__init__(message, reason=reason, path=path)


class InvalidSanitizerModeError(BldError):
    """Raised when a requested sanitizer mode is unknown."""

    def __init__(
        self,
        message: str,
        *,
        reason: str = "invalid_sanitizer_mode",
        path: Path | str | None = None,
    ) -> None:
        super().__init__(message, reason=reason, path=path)


class McdcVersionRequiredError(BldError):
    """Raised when MC/DC is requested but the compiler version text is missing.

    ``plan_mcdc`` gates MC/DC on the real compiler version (the 2026-11-27
    owner decision: a GCC older than 14 is "not available", never guessed).
    Planning without version evidence would invent a verdict, so the request
    is refused fail-closed; the other coverage kinds are unaffected.
    """

    def __init__(
        self,
        message: str,
        *,
        reason: str = "mcdc_version_required",
        path: Path | str | None = None,
    ) -> None:
        super().__init__(message, reason=reason, path=path)

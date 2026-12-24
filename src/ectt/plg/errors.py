"""Error classes for ectt extension points.

Satisfies: TOOL-PLG-010.
"""

from __future__ import annotations

from pathlib import Path
from typing import ClassVar

from ectt.core.fs import CoreError

__all__ = [
    "PlgError",
    "InvalidExtensionPointError",
    "DuplicateExtensionPointError",
    "UnknownExtensionPointError",
    "InvalidAiProviderError",
    "DuplicateAiProviderError",
    "UnknownAiProviderError",
    "IncompatibleAiProviderError",
    "RemoteAiProviderError",
    "UntrustedExtensionsError",
]


class PlgError(CoreError):
    """Base exception for ectt extension-point operations."""

    category: ClassVar[str] = "extension"

    def __init__(
        self,
        message: str,
        *,
        reason: str = "extension_error",
        path: Path | str | None = None,
    ) -> None:
        super().__init__(message, reason=reason, path=path)


class InvalidExtensionPointError(PlgError):
    """Raised when an extension-point descriptor is malformed."""

    def __init__(
        self,
        message: str,
        *,
        reason: str = "invalid_extension_point",
        path: Path | str | None = None,
    ) -> None:
        super().__init__(message, reason=reason, path=path)


class DuplicateExtensionPointError(PlgError):
    """Raised when an extension point is registered under an identifier already in use."""

    def __init__(
        self,
        message: str,
        *,
        reason: str = "duplicate_extension_point",
        path: Path | str | None = None,
    ) -> None:
        super().__init__(message, reason=reason, path=path)


class UnknownExtensionPointError(PlgError):
    """Raised when a lookup names an extension point that is not defined."""

    def __init__(
        self,
        message: str,
        *,
        reason: str = "unknown_extension_point",
        path: Path | str | None = None,
    ) -> None:
        super().__init__(message, reason=reason, path=path)


class InvalidAiProviderError(PlgError):
    """Raised when an AI-provider descriptor is malformed."""

    def __init__(
        self,
        message: str,
        *,
        reason: str = "invalid_ai_provider",
        path: Path | str | None = None,
    ) -> None:
        super().__init__(message, reason=reason, path=path)


class DuplicateAiProviderError(PlgError):
    """Raised when an AI-provider identifier is registered twice."""

    def __init__(
        self,
        message: str,
        *,
        reason: str = "duplicate_ai_provider",
        path: Path | str | None = None,
    ) -> None:
        super().__init__(message, reason=reason, path=path)


class UnknownAiProviderError(PlgError):
    """Raised when a feature resolves an AI-provider that is not registered."""

    def __init__(
        self,
        message: str,
        *,
        reason: str = "unknown_ai_provider",
        path: Path | str | None = None,
    ) -> None:
        super().__init__(message, reason=reason, path=path)


class IncompatibleAiProviderError(PlgError):
    """Raised when a registered AI-provider fails capability or version negotiation."""

    def __init__(
        self,
        message: str,
        *,
        reason: str = "incompatible_ai_provider",
        path: Path | str | None = None,
    ) -> None:
        super().__init__(message, reason=reason, path=path)


class RemoteAiProviderError(PlgError):
    """Raised when a remote AI-provider is resolved without saying remote use is allowed."""

    def __init__(
        self,
        message: str,
        *,
        reason: str = "remote_ai_provider",
        path: Path | str | None = None,
    ) -> None:
        super().__init__(message, reason=reason, path=path)


class UntrustedExtensionsError(PlgError):
    """Raised before any extension module runs, when its directory is not trusted."""

    def __init__(
        self,
        message: str,
        *,
        reason: str = "untrusted_extensions",
        path: Path | str | None = None,
    ) -> None:
        super().__init__(message, reason=reason, path=path)

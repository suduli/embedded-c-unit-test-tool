# implements: TOOL-AIF-010, TOOL-AIF-030, TOOL-AIF-040, TOOL-AIF-050
"""The one place a feature obtains an AI provider (WP-AIF-01/02/03).

AI is off unless a provider is selected. A provider that does not declare itself
local is remote: it is built only when the user enabled remote use for this
session, and each prompt is shown, with its recipient, before it is sent.

The gate controls what the tool asks a provider to do. A provider is third-party
code, so it cannot stop one that declares itself local and connects anyway.

Satisfies: TOOL-AIF-010, TOOL-AIF-030, TOOL-AIF-040, TOOL-AIF-050.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import ClassVar, Protocol

from ectt.core.fs import CoreError
from ectt.plg.aiprovider import AiProviderRegistry

__all__ = [
    "AiDisabledError",
    "AiProvider",
    "AiSession",
    "AiSettings",
    "Disclose",
    "RemoteNotEnabledError",
    "open_session",
]

#: Shows the user the recipient and the exact data; raising stops the send.
Disclose = Callable[[str, str], None]


class AiDisabledError(CoreError):
    """An AI feature was asked for while AI is off."""

    category: ClassVar[str] = "ai"


class RemoteNotEnabledError(CoreError):
    """A remote provider was asked for without what sending requires."""

    category: ClassVar[str] = "ai"


class AiProvider(Protocol):
    def generate(self, prompt: str) -> str: ...


@dataclass(frozen=True)
class AiSettings:
    """One session's choice. The defaults leave AI off; nothing here is persisted."""

    provider_id: str | None = None
    remote_enabled: bool = False


class AiSession:
    def __init__(
        self, provider: AiProvider, recipient: str = "", disclose: Disclose | None = None
    ) -> None:
        self._provider = provider
        self._recipient = recipient
        self._disclose = disclose

    def generate(self, prompt: str) -> str:
        if self._disclose is not None:
            self._disclose(self._recipient, prompt)
        return self._provider.generate(prompt)


def open_session(
    registry: AiProviderRegistry,
    settings: AiSettings | None = None,
    *,
    disclose: Disclose | None = None,
) -> AiSession:
    """Return a session for the selected provider, or refuse before building it."""
    settings = settings or AiSettings()
    if settings.provider_id is None:
        raise AiDisabledError("AI assistance is off; select a provider to use it", reason="ai_off")
    descriptor = registry.lookup(settings.provider_id)
    remote = descriptor.local is not True
    if remote and not (
        settings.remote_enabled is True and descriptor.recipient.strip() and disclose
    ):
        raise RemoteNotEnabledError(
            f"'{descriptor.provider_id}' is a remote provider: it needs to be enabled for this "
            "session, to name its recipient, and a way to show what will be sent",
            reason="remote_not_enabled",
        )
    provider = registry.resolve(
        descriptor.provider_id,
        required_capabilities={"generate"},
        required_interface_version="1.0",
    )
    if remote:
        return AiSession(provider, descriptor.recipient, disclose)  # type: ignore[arg-type]
    return AiSession(provider)  # type: ignore[arg-type]

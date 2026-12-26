"""AI assist (CMP-AIF): optional, off by default, nothing sent without consent."""

from ectt.aif.fake import fake_provider
from ectt.aif.session import (
    AiDisabledError,
    AiSession,
    AiSettings,
    RemoteNotEnabledError,
    open_session,
)

__all__ = [
    "AiDisabledError",
    "AiSession",
    "AiSettings",
    "RemoteNotEnabledError",
    "fake_provider",
    "open_session",
]

"""AI assist (CMP-AIF): optional, off by default, nothing sent without consent."""

from ectt.aif.artifacts import validated_case
from ectt.aif.fake import fake_provider
from ectt.aif.provenance import ProvenanceError, ProvenanceLog
from ectt.aif.session import (
    AiDisabledError,
    AiOutcome,
    AiRequestError,
    AiSession,
    AiSettings,
    RemoteNotEnabledError,
    open_session,
)

__all__ = [
    "AiDisabledError",
    "AiOutcome",
    "AiRequestError",
    "AiSession",
    "AiSettings",
    "ProvenanceError",
    "ProvenanceLog",
    "RemoteNotEnabledError",
    "fake_provider",
    "open_session",
    "validated_case",
]

"""AI assist (CMP-AIF): optional, off by default, nothing sent without consent."""

from ectt.aif.artifacts import validated_case
from ectt.aif.fake import fake_provider
from ectt.aif.features import (
    Explanation,
    LinkProposal,
    NamingProposal,
    StubProposal,
    confirm_link,
    explain_failure,
    propose_cases,
    propose_links,
    propose_naming,
    propose_stub_body,
)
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
    "Explanation",
    "LinkProposal",
    "NamingProposal",
    "ProvenanceError",
    "ProvenanceLog",
    "RemoteNotEnabledError",
    "StubProposal",
    "confirm_link",
    "explain_failure",
    "fake_provider",
    "open_session",
    "propose_cases",
    "propose_links",
    "propose_naming",
    "propose_stub_body",
    "validated_case",
]

"""A deterministic local provider for tests and demonstrations: no model, no network."""

from __future__ import annotations

import hashlib

from ectt.plg.aiprovider import AiProviderDescriptor

__all__ = ["fake_provider"]


class _Fake:
    def generate(self, prompt: str) -> str:
        return "fake:" + hashlib.sha256(prompt.encode("utf-8")).hexdigest()[:16]


def fake_provider() -> AiProviderDescriptor:
    return AiProviderDescriptor(
        provider_id="fake",
        interface_version="1.0",
        capabilities=frozenset({"generate"}),
        factory=_Fake,
        local=True,
    )

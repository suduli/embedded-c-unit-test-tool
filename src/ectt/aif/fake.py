# implements: TOOL-AIF-050
"""A deterministic local provider for tests and demonstrations: no model, no network."""

from __future__ import annotations

import hashlib
from collections.abc import Callable, Mapping
from typing import Any

from ectt.plg.aiprovider import AiProviderDescriptor

__all__ = ["fake_provider"]

Respond = Callable[[Mapping[str, Any]], Any]


def _canned(request: Mapping[str, Any]) -> dict[str, Any]:
    schema = request["output_schema"]
    if schema["kind"] == "artifact":
        digest = hashlib.sha256(request["prompt"].encode("utf-8")).hexdigest()[:16]
        result: dict[str, Any] = {"kind": "artifact", "text": "fake:" + digest}
    elif schema["kind"] == "choice":
        result = {"kind": "choice", "value": schema["allowed"][0]}
    elif schema["kind"] == "boolean":
        result = {"kind": "boolean", "value": False}
    else:
        result = {"kind": "score", "value": schema["minimum"], "units": schema["units"]}
    return {
        "interface_version": "1.0",
        "request_id": request["request_id"],
        "model_id": "fake",
        "model_version": "1",
        "result": result,
    }


class _Fake:
    def __init__(self, respond: Respond) -> None:
        self.respond = respond


def fake_provider(respond: Respond | None = None) -> AiProviderDescriptor:
    """``respond`` scripts the replies, so a test can give any answer, bad ones included."""
    return AiProviderDescriptor(
        provider_id="fake",
        interface_version="1.0",
        capabilities=frozenset({"generate", "decide"}),
        factory=lambda: _Fake(respond or _canned),
        local=True,
    )

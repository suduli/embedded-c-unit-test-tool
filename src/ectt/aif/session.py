# implements: TOOL-AIF-010, TOOL-AIF-030, TOOL-AIF-040, TOOL-AIF-050
# implements: TOOL-AIF-150, TOOL-AIF-180, TOOL-AIF-220, TOOL-AIF-230
"""The one place a feature obtains and calls an AI provider (WP-AIF-01/02/03/06/14).

AI is off unless a provider is selected. A provider that does not declare itself
local is remote: it is built only when the user enabled remote use for this
session, and each request is shown, with its recipient, before it is sent.

Every call is bounded in time and size. A reply is untrusted until it has been
checked against what was asked; a failed, late or invalid one yields an outcome
with no value. A request is recorded before it is sent, and is not sent if that
fails. Each attempt is recorded before its outcome is returned, so a failure
changes nothing and is still visible.

The gate controls what the tool asks a provider to do. A provider is third-party
code, so it cannot stop one that declares itself local and connects anyway.

Satisfies: TOOL-AIF-010, TOOL-AIF-030, TOOL-AIF-040, TOOL-AIF-050, TOOL-AIF-150,
TOOL-AIF-180, TOOL-AIF-220, TOOL-AIF-230.
"""

from __future__ import annotations

import hashlib
import json
import math
import queue
import threading
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, ClassVar, Protocol

from ectt.aif.provenance import ProvenanceLog
from ectt.core.determinism import canonical_json
from ectt.core.fs import CoreError
from ectt.plg.aiprovider import AiProviderRegistry

__all__ = [
    "AiDisabledError",
    "AiOutcome",
    "AiProvider",
    "AiRequestError",
    "AiSession",
    "AiSettings",
    "Disclose",
    "RemoteNotEnabledError",
    "open_session",
]

#: Shows the user the recipient and the exact data; raising stops the send.
Disclose = Callable[[str, str], None]

INTERFACE_VERSION = "1.0"
ROLES = ("generate", "decide")
_DECISIONS = ("choice", "boolean", "score")
_REPLY_KEYS = {"interface_version", "request_id", "model_id", "model_version", "result"}


class AiDisabledError(CoreError):
    """An AI feature was asked for while AI is off."""

    category: ClassVar[str] = "ai"


class RemoteNotEnabledError(CoreError):
    """A remote provider was asked for without what sending requires."""

    category: ClassVar[str] = "ai"


class AiRequestError(CoreError):
    """The caller asked for something that cannot be asked or checked."""

    category: ClassVar[str] = "ai"


class AiProvider(Protocol):
    def respond(self, request: Mapping[str, Any]) -> Mapping[str, Any]: ...


@dataclass(frozen=True)
class AiSettings:
    """One role's choice for one session. The defaults leave AI off; nothing is persisted."""

    provider_id: str | None = None
    remote_enabled: bool = False
    max_seconds: float = 30.0
    max_tokens: int = 2048
    temperature: float = 0.0
    seed: int = 0

    def __post_init__(self) -> None:
        if not (math.isfinite(self.max_seconds) and self.max_seconds > 0):
            raise AiRequestError("max_seconds must be a positive number", reason="invalid_limit")
        if self.max_tokens <= 0:
            raise AiRequestError("max_tokens must be positive", reason="invalid_limit")
        if not (math.isfinite(self.temperature) and self.temperature >= 0):
            raise AiRequestError("temperature must be zero or more", reason="invalid_parameter")


@dataclass(frozen=True)
class AiOutcome:
    """``ok`` with a checked value, or ``abstain``/``error`` with a code and no value."""

    request_id: str
    status: str
    code: str = ""
    value: str | bool | float | None = None
    confidence: float | None = None


def _tokens(text: str) -> int:
    # shortcut: no tokenizer is bundled, so four UTF-8 bytes count as one token; use the
    # model's own count once a real provider reports it.
    return (len(text.encode("utf-8", "replace")) + 3) // 4


def _finite(value: object) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool) and math.isfinite(value)


class AiSession:
    def __init__(
        self,
        provider: AiProvider,
        settings: AiSettings,
        log: ProvenanceLog,
        role: str,
        recipient: str = "",
        disclose: Disclose | None = None,
        provider_id: str = "",
    ) -> None:
        self.provider_id = provider_id
        self._provider = provider
        self._settings = settings
        self._log = log
        self._role = role
        self._recipient = recipient
        self._disclose = disclose

    def generate(self, prompt: str) -> AiOutcome:
        return self._call("generate", prompt, {"kind": "artifact"})

    def decide(
        self,
        question: str,
        *,
        kind: str,
        allowed: Sequence[str] = (),
        minimum: float | None = None,
        maximum: float | None = None,
        units: str = "",
        confidence_required: bool = False,
    ) -> AiOutcome:
        """Ask one typed question. The answer is advice: it changes no measured result."""
        if kind not in _DECISIONS:
            raise AiRequestError(f"unknown decision kind '{kind}'", reason="invalid_schema")
        schema: dict[str, Any] = {"kind": kind, "confidence_required": confidence_required}
        if kind == "choice":
            if not allowed:
                raise AiRequestError("a choice needs allowed labels", reason="invalid_schema")
            schema["allowed"] = list(allowed)
        if kind == "score":
            if minimum is None or maximum is None or not (
                _finite(minimum) and _finite(maximum) and minimum < maximum
            ):
                raise AiRequestError("a score needs a finite range", reason="invalid_schema")
            schema.update(minimum=minimum, maximum=maximum, units=units)
        return self._call("decide", question, schema)

    def _call(self, role: str, prompt: str, schema: dict[str, Any]) -> AiOutcome:
        if role != self._role:
            raise AiRequestError(
                f"this session was opened to {self._role}, not to {role}", reason="wrong_role"
            )
        # A call interrupted after sending left only its request record; its id stays taken.
        used = {
            r["request_id"] for r in self._log.records() if r["type"] in ("request", "attempt")
        }
        request: dict[str, Any] = {
            "interface_version": INTERFACE_VERSION,
            "request_id": f"ai.{len(used) + 1}",
            "role": role,
            "prompt": prompt,
            "parameters": {"temperature": self._settings.temperature, "seed": self._settings.seed},
            "max_tokens": self._settings.max_tokens,
            "output_schema": schema,
        }
        record: dict[str, Any] = {
            "type": "attempt",
            "request_id": request["request_id"],
            "request": request,
            "provider_id": self.provider_id,
            "generated_at": self._log.clock.isoformat(),
        }
        if self._recipient:
            record["recipient"] = self._recipient
        sent = canonical_json(request, indent=None)
        try:
            sent.encode("utf-8")
        except UnicodeEncodeError as exc:
            raise AiRequestError(
                "the request is not valid Unicode, so it could not be recorded",
                reason="invalid_text",
            ) from exc
        code, reply = "budget_exceeded", None
        if _tokens(prompt) <= self._settings.max_tokens:
            if self._disclose is not None:
                self._disclose(self._recipient, sent)
            self._log.append({**record, "type": "request"})  # raising here stops the send
            code, reply = self._send(sent)
        outcome = AiOutcome(request["request_id"], "error", code)
        if reply is not None:
            try:
                # A reply that cannot be written down in full is not a usable reply.
                raw = json.dumps(reply, ensure_ascii=False).encode("utf-8")
                record["response_digest"] = hashlib.sha256(raw).hexdigest()
                outcome = self._check(request, reply, record)
            except Exception:  # noqa: BLE001 - untrusted data; every failure is recorded
                outcome = AiOutcome(request["request_id"], "error", "invalid_response")
        record.update(status=outcome.status, code=outcome.code, value=outcome.value)
        if outcome.confidence is not None:
            record["confidence"] = outcome.confidence
        self._log.append(record)
        return outcome

    def _send(self, sent: str) -> tuple[str, object]:
        """Return ``("", reply)``, or a failure code. A late reply is never picked up."""
        replies: queue.Queue[tuple[str, object]] = queue.Queue(maxsize=1)
        request = json.loads(sent)  # the provider gets exactly what was shown

        def work() -> None:
            try:
                replies.put(("", self._provider.respond(request)))
            except Exception:  # noqa: BLE001 - third-party code; every failure is recorded
                # The provider's message is not kept: it may hold credentials or source.
                replies.put(("provider_failure", None))

        # A daemon thread: an overdue provider is abandoned and cannot hold up the exit.
        threading.Thread(target=work, daemon=True).start()
        try:
            code, reply = replies.get(timeout=self._settings.max_seconds)
        except queue.Empty:
            return "timeout", None
        if not code and reply is None:
            return "invalid_response", None
        return code, reply

    def _check(
        self, request: dict[str, Any], reply: object, record: dict[str, Any]
    ) -> AiOutcome:
        request_id = request["request_id"]
        invalid = AiOutcome(request_id, "error", "invalid_response")
        if not isinstance(reply, Mapping) or set(reply) != _REPLY_KEYS:
            return invalid
        model = (reply["model_id"], reply["model_version"])
        result = reply["result"]
        if (
            reply["interface_version"] != INTERFACE_VERSION
            or reply["request_id"] != request_id
            or not all(isinstance(m, str) and m.strip() for m in model)
            or not isinstance(result, Mapping)
        ):
            return invalid
        record.update(model_id=model[0], model_version=model[1])
        schema = request["output_schema"]
        kind = schema["kind"]
        keys = set(result)
        if result.get("kind") != kind:
            return invalid
        if kind == "artifact":
            text = result.get("text")
            if keys != {"kind", "text"} or not isinstance(text, str) or not text.strip():
                return invalid
            if _tokens(text) > self._settings.max_tokens:
                return AiOutcome(request_id, "error", "budget_exceeded")
            return AiOutcome(request_id, "ok", value=text)
        expected = {"kind", "value"} | ({"units"} if kind == "score" else set())
        if keys - {"confidence"} != expected:
            return invalid
        value = result["value"]
        if kind == "choice" and value not in schema["allowed"]:
            return invalid
        if kind == "boolean" and not isinstance(value, bool):
            return invalid
        if kind == "score" and not (
            _finite(value)
            and schema["minimum"] <= value <= schema["maximum"]
            and result["units"] == schema["units"]
        ):
            return invalid
        confidence: Any = result.get("confidence")
        if "confidence" in keys and not (_finite(confidence) and 0 <= confidence <= 1):
            return invalid
        if confidence is None and schema["confidence_required"]:
            return AiOutcome(request_id, "abstain", "confidence_absent")
        return AiOutcome(request_id, "ok", value=value, confidence=confidence)


def open_session(
    registry: AiProviderRegistry,
    settings: AiSettings | None = None,
    *,
    log: ProvenanceLog,
    role: str = "generate",
    disclose: Disclose | None = None,
) -> AiSession:
    """Return a session for the selected provider, or refuse before building it.

    Generation and decision are separate roles with their own settings, so they
    may use different providers.
    """
    settings = settings or AiSettings()
    if settings.provider_id is None:
        raise AiDisabledError("AI assistance is off; select a provider to use it", reason="ai_off")
    if role not in ROLES:
        raise AiRequestError(f"unknown AI role '{role}'", reason="unknown_role")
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
        required_capabilities={role},
        required_interface_version=INTERFACE_VERSION,
        allow_remote=remote,
    )
    return AiSession(
        provider,  # type: ignore[arg-type]
        settings,
        log,
        role,
        descriptor.recipient if remote else "",
        disclose if remote else None,
        descriptor.provider_id,
    )

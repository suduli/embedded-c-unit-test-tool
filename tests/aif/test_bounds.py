"""Bounded calls, validated replies and the append-only record (WP-AIF-04/05/06/14/15).

Verifies: TOOL-AIF-150, TOOL-AIF-160, TOOL-AIF-180, TOOL-AIF-190, TOOL-AIF-220, TOOL-AIF-230,
TOOL-AIF-250, TOOL-AIF-260.
"""

from __future__ import annotations

import ast
import pathlib
import threading

import pytest

from ectt.aif import AiSettings, ProvenanceLog, fake_provider, open_session
from ectt.core.determinism import FixedClock
from ectt.core.fs import CoreError
from ectt.plg import (
    AiProviderDescriptor,
    AiProviderRegistry,
    IncompatibleAiProviderError,
)

ROOT = pathlib.Path(__file__).resolve().parents[2]


@pytest.fixture
def log(tmp_path: pathlib.Path) -> ProvenanceLog:
    return ProvenanceLog(tmp_path / "ai.jsonl", FixedClock())


def _registry(respond=None, *, local: bool = True) -> AiProviderRegistry:
    registry = AiProviderRegistry()
    descriptor = fake_provider(respond)
    if not local:
        descriptor = AiProviderDescriptor(
            "fake", "1.0", descriptor.capabilities, descriptor.factory, recipient="Example AI"
        )
    registry.register(descriptor)
    return registry


def _reply(result, **changes):
    def respond(request):
        reply = {
            "interface_version": "1.0",
            "request_id": request["request_id"],
            "model_id": "m",
            "model_version": "1",
            "result": result,
        }
        reply.update(changes)
        return reply

    return respond


def test_a_good_reply_is_recorded_with_what_made_it(log) -> None:
    """verifies: TOOL-AIF-160, TOOL-AIF-180, TOOL-AIF-190"""
    settings = AiSettings("fake", temperature=0.5, seed=7, max_tokens=99)
    outcome = open_session(_registry(), settings, log=log).generate("hello")
    assert outcome.status == "ok" and outcome.value.startswith("fake:")
    request, record = log.records()
    assert request["type"] == "request"
    assert record["request"]["prompt"] == "hello"
    assert record["request"]["parameters"] == {"seed": 7, "temperature": 0.5}
    assert record["request"]["max_tokens"] == 99
    assert (record["provider_id"], record["model_id"], record["model_version"]) == ("fake", "fake", "1")
    assert record["generated_at"] == FixedClock().isoformat()
    assert len(record["response_digest"]) == 64 and "recipient" not in record


def test_the_log_only_grows(log) -> None:
    """verifies: TOOL-AIF-160"""
    session = open_session(_registry(), AiSettings("fake"), log=log)
    session.generate("one")
    before = log.path.read_bytes()
    session.generate("two")
    assert log.path.read_bytes().startswith(before)
    assert b"\r" not in log.path.read_bytes()
    assert [r["request_id"] for r in log.records()] == ["ai.1", "ai.1", "ai.2", "ai.2"]


def _validation(log, request_id: str, disposition: str) -> None:
    log.append({"type": "validation", "request_id": request_id, "disposition": disposition})


def test_a_review_names_a_user_and_is_a_new_record(log) -> None:
    """verifies: TOOL-AIF-090"""
    outcome = open_session(_registry(), AiSettings("fake"), log=log).generate("x")
    assert log.review_state(outcome.request_id) == "unreviewed"
    with pytest.raises(CoreError):
        log.review(outcome.request_id, "  ")
    with pytest.raises(CoreError):
        log.review("ai.99", "reviewer-1")
    with pytest.raises(CoreError):  # not yet accepted by the gate
        log.review(outcome.request_id, "reviewer-1")
    _validation(log, outcome.request_id, "rejected")
    with pytest.raises(CoreError):
        log.review(outcome.request_id, "reviewer-1")
    _validation(log, outcome.request_id, "accepted")
    before = log.path.read_bytes()
    log.review(outcome.request_id, "reviewer-1")
    assert log.review_state(outcome.request_id) == "reviewed"
    assert log.path.read_bytes().startswith(before)


def test_a_late_reply_is_dropped_and_recorded(log) -> None:
    """verifies: TOOL-AIF-150"""
    release = threading.Event()

    def slow(request):
        release.wait(5)
        return _reply({"kind": "artifact", "text": "late"})(request)

    session = open_session(_registry(slow), AiSettings("fake", max_seconds=0.05), log=log)
    outcome = session.generate("x")
    release.set()
    assert (outcome.status, outcome.code, outcome.value) == ("error", "timeout", None)
    assert log.records()[-1]["code"] == "timeout"


def test_a_prompt_over_the_budget_is_not_sent(log) -> None:
    """verifies: TOOL-AIF-150"""
    sent: list[object] = []
    session = open_session(_registry(sent.append), AiSettings("fake", max_tokens=2), log=log)
    assert session.generate("x" * 100).code == "budget_exceeded"
    assert sent == []
    assert log.records()[0]["code"] == "budget_exceeded"


def test_a_reply_over_the_budget_is_rejected(log) -> None:
    """verifies: TOOL-AIF-150"""
    long = _reply({"kind": "artifact", "text": "y" * 100})
    outcome = open_session(_registry(long), AiSettings("fake", max_tokens=10), log=log).generate("x")
    assert (outcome.code, outcome.value) == ("budget_exceeded", None)


@pytest.mark.parametrize(
    "settings",
    [{"max_seconds": 0}, {"max_seconds": float("nan")}, {"max_tokens": 0}, {"temperature": -1.0}],
)
def test_unusable_limits_are_refused(settings) -> None:
    """verifies: TOOL-AIF-150, TOOL-AIF-180"""
    with pytest.raises(CoreError):
        AiSettings("fake", **settings)


def test_a_failing_provider_does_not_raise_and_its_message_is_not_kept(log) -> None:
    """verifies: TOOL-AIF-150"""

    def boom(request):
        raise RuntimeError("token=abc123")

    outcome = open_session(_registry(boom), AiSettings("fake"), log=log).generate("x")
    assert outcome.code == "provider_failure"
    assert b"abc123" not in log.path.read_bytes()


@pytest.mark.parametrize(
    "respond",
    [
        lambda request: "text",
        _reply({"kind": "artifact", "text": "a"}, request_id="other"),
        _reply({"kind": "artifact", "text": "a"}, interface_version="2.0"),
        _reply({"kind": "artifact", "text": "a"}, model_version=""),
        _reply({"kind": "artifact", "text": "a"}, extra=1),
        _reply({"kind": "artifact"}),
        _reply({"kind": "choice", "value": "a"}),
    ],
)
def test_an_invalid_generation_reply_is_rejected_and_recorded(log, respond) -> None:
    """verifies: TOOL-AIF-210"""
    outcome = open_session(_registry(respond), AiSettings("fake"), log=log).generate("x")
    assert (outcome.status, outcome.code, outcome.value) == ("error", "invalid_response", None)
    assert log.records()[-1]["code"] == "invalid_response"


def _decide(log, respond, **question):
    session = open_session(_registry(respond), AiSettings("fake"), role="decide", log=log)
    return session.decide("which?", **question)


@pytest.mark.parametrize(
    ("question", "result", "value"),
    [
        ({"kind": "choice", "allowed": ("a", "b")}, {"kind": "choice", "value": "b"}, "b"),
        ({"kind": "boolean"}, {"kind": "boolean", "value": False, "confidence": 0.5}, False),
        (
            {"kind": "score", "minimum": 0, "maximum": 1, "units": "p"},
            {"kind": "score", "value": 0.25, "units": "p"},
            0.25,
        ),
    ],
)
def test_a_typed_decision_passes_validation(log, question, result, value) -> None:
    """verifies: TOOL-AIF-220"""
    outcome = _decide(log, _reply(result), **question)
    assert outcome.status == "ok" and outcome.value == value
    assert outcome.confidence == result.get("confidence")


@pytest.mark.parametrize(
    ("question", "result"),
    [
        ({"kind": "choice", "allowed": ("a",)}, {"kind": "choice", "value": "z"}),
        ({"kind": "choice", "allowed": ("a",)}, {"kind": "boolean", "value": True}),
        ({"kind": "boolean"}, {"kind": "boolean", "value": 1}),
        ({"kind": "boolean"}, {"kind": "boolean", "value": True, "confidence": 2}),
        ({"kind": "boolean"}, {"kind": "boolean", "value": True, "confidence": None}),
        ({"kind": "score", "minimum": 0, "maximum": 1}, {"kind": "score", "value": 1.5, "units": ""}),
        ({"kind": "score", "minimum": 0, "maximum": 1}, {"kind": "score", "value": True, "units": ""}),
        (
            {"kind": "score", "minimum": 0, "maximum": 1},
            {"kind": "score", "value": float("nan"), "units": ""},
        ),
    ],
)
def test_an_invalid_decision_gives_no_value(log, question, result) -> None:
    """verifies: TOOL-AIF-210, TOOL-AIF-220"""
    outcome = _decide(log, _reply(result), **question)
    assert (outcome.status, outcome.code, outcome.value) == ("error", "invalid_response", None)


def test_a_required_confidence_that_is_absent_abstains(log) -> None:
    """verifies: TOOL-AIF-220"""
    respond = _reply({"kind": "boolean", "value": True})
    outcome = _decide(log, respond, kind="boolean", confidence_required=True)
    assert (outcome.status, outcome.code, outcome.value) == ("abstain", "confidence_absent", None)


@pytest.mark.parametrize(
    "question",
    [{"kind": "text"}, {"kind": "choice"}, {"kind": "score"}, {"kind": "score", "minimum": 1, "maximum": 0}],
)
def test_an_unanswerable_question_is_refused(log, question) -> None:
    """verifies: TOOL-AIF-220"""
    with pytest.raises(CoreError):
        _decide(log, None, **question)
    assert log.records() == []


def test_a_role_the_provider_lacks_is_denied(log) -> None:
    """verifies: TOOL-AIF-230, TOOL-AIF-260"""
    registry = AiProviderRegistry()
    registry.register(AiProviderDescriptor("gen", "1.0", frozenset({"generate"}), object, local=True))
    with pytest.raises(IncompatibleAiProviderError):
        open_session(registry, AiSettings("gen"), role="decide", log=log)


def test_a_session_serves_one_role(log) -> None:
    """verifies: TOOL-AIF-230"""
    with pytest.raises(CoreError):
        open_session(_registry(), AiSettings("fake"), log=log).decide("?", kind="boolean")


@pytest.mark.parametrize("local", [True, False], ids=["local", "remote"])
@pytest.mark.parametrize("role", ["generate", "decide"])
def test_one_adapter_meets_the_contract_declared_local_or_remote(log, local, role) -> None:
    """verifies: TOOL-AIF-250, TOOL-AIF-260"""
    shown: list[str] = []
    session = open_session(
        _registry(local=local),
        AiSettings("fake", remote_enabled=not local),
        role=role,
        log=log,
        disclose=lambda to, data: shown.append(data),
    )
    outcome = session.generate("p") if role == "generate" else session.decide("p", kind="boolean")
    assert outcome.status == "ok"
    assert bool(shown) is not local
    if shown:
        assert '"prompt":"p"' in shown[0] and '"seed":0' in shown[0]


def test_no_code_imports_a_vendor_sdk() -> None:
    """verifies: TOOL-AIF-260"""
    vendors = {
        "anthropic", "cohere", "google", "groq", "huggingface_hub", "langchain", "litellm",
        "llama_cpp", "mistralai", "ollama", "openai", "torch", "transformers", "typesafe",
    }  # fmt: skip
    found = []
    for path in (ROOT / "src" / "ectt").rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                names = [node.module or ""]
            else:
                continue
            found += [(path.name, n) for n in names if n.split(".")[0] in vendors]
    assert found == []


@pytest.mark.parametrize("separator", ["\u2028", "\u2029", "\u0085"])
def test_unicode_line_separators_do_not_damage_the_log(log, separator) -> None:
    """verifies: TOOL-AIF-160"""
    reply = _reply({"kind": "artifact", "text": f"c{separator}d"})
    session = open_session(_registry(reply), AiSettings("fake"), log=log)
    session.generate(f"a{separator}b")
    assert session.generate("x").status == "ok"
    first = log.attempt("ai.1")
    assert (first["request"]["prompt"], first["value"]) == (f"a{separator}b", f"c{separator}d")


@pytest.mark.parametrize(
    ("question", "respond"),
    [
        (
            {"kind": "score", "minimum": 0, "maximum": 1},
            _reply({"kind": "score", "value": 10**400, "units": ""}),
        ),
        ({"kind": "boolean"}, _reply({"kind": "boolean", "value": True, "confidence": 10**400})),
        ({"kind": "boolean"}, _reply({"kind": "boolean", "value": True}, model_id="\ud800")),
        ({"kind": "choice", "allowed": ("a",)}, _reply({"kind": "choice", "value": ["\ud800"]})),
    ],
    ids=["huge-score", "huge-confidence", "surrogate-model", "surrogate-value"],
)
def test_a_reply_that_breaks_the_check_is_still_recorded(log, question, respond) -> None:
    """verifies: TOOL-AIF-210"""
    outcome = _decide(log, respond, **question)
    assert (outcome.status, outcome.code, outcome.value) == ("error", "invalid_response", None)
    assert log.records()[-1]["code"] == "invalid_response"


def test_a_prompt_that_cannot_be_recorded_is_not_sent(log) -> None:
    """verifies: TOOL-AIF-160"""
    sent: list[object] = []
    session = open_session(_registry(sent.append), AiSettings("fake"), log=log)
    with pytest.raises(CoreError):
        session.generate("\ud800")
    assert sent == [] and log.records() == []


def test_the_request_is_recorded_before_it_is_sent(log) -> None:
    """verifies: TOOL-AIF-160"""
    seen: list[list[str]] = []

    def respond(request):
        seen.append([r["type"] for r in log.records()])
        return _reply({"kind": "artifact", "text": "a"})(request)

    open_session(_registry(respond), AiSettings("fake"), log=log).generate("x")
    assert seen == [["request"]]


def test_nothing_is_sent_when_the_request_cannot_be_recorded(log, monkeypatch) -> None:
    """verifies: TOOL-AIF-160"""
    sent: list[object] = []
    session = open_session(_registry(sent.append), AiSettings("fake"), log=log)

    def full(record):
        raise OSError("disk full")

    monkeypatch.setattr(log, "append", full)
    with pytest.raises(OSError, match="disk full"):
        session.generate("x")
    assert sent == []


def test_a_request_id_is_not_reused_after_an_interrupted_call(log) -> None:
    """verifies: TOOL-AIF-160"""
    log.append({"type": "request", "request_id": "ai.1"})  # sent, then the process died
    session = open_session(_registry(), AiSettings("fake", max_tokens=20), log=log)
    assert session.generate("x" * 200).request_id == "ai.2"  # over budget: nothing sent
    assert session.generate("x").request_id == "ai.3"

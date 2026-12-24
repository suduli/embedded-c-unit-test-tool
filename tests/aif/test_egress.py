"""Nothing leaves the machine unless a remote provider is enabled (WP-AIF-03).

Verifies: TOOL-AIF-010, TOOL-AIF-030, TOOL-AIF-040, TOOL-AIF-050.

Tests in this process run with sockets and name resolution blocked, so any
connection fails. The "loads no AI code" test runs in a subprocess without that
block: it checks which modules load, not egress. No provider here is a real client.
"""

from __future__ import annotations

import json
import pathlib
import socket
import subprocess
import sys

import pytest

from ectt.aif import (
    AiDisabledError,
    AiSettings,
    ProvenanceLog,
    RemoteNotEnabledError,
    fake_provider,
    open_session,
)
from ectt.core.determinism import FixedClock
from ectt.plg import AiProviderDescriptor, AiProviderRegistry, RemoteAiProviderError

ROOT = pathlib.Path(__file__).resolve().parents[2]
SOURCE = "int secret_algorithm(void) { return 42; }"
ADDRESS = ("198.51.100.1", 443)  # TEST-NET-2: never routed


class Blocked(Exception):
    """A test tried to reach the network."""


def _blocked(*args: object, **kwargs: object) -> None:
    raise Blocked


@pytest.fixture
def log(tmp_path: pathlib.Path) -> ProvenanceLog:
    return ProvenanceLog(tmp_path / "ai.jsonl", FixedClock())


@pytest.fixture(autouse=True)
def _no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("connect", "connect_ex", "sendto"):
        monkeypatch.setattr(socket.socket, name, _blocked)
    for name in ("create_connection", "getaddrinfo", "gethostbyname"):
        monkeypatch.setattr(socket, name, _blocked)


class Sender:
    """What a remote client would do: send the request over the network."""

    def __init__(self, events: list[str] | None = None) -> None:
        self.events = [] if events is None else events

    def respond(self, request: object) -> object:
        self.events.append("sent")  # before the socket: its error is swallowed by the session
        socket.create_connection(ADDRESS).sendall(str(request).encode())
        return "sent"


def _remote(
    built: list[str], events: list[str] | None = None, **declared: object
) -> AiProviderRegistry:
    def factory() -> object:
        built.append("factory")
        return Sender(events)

    registry = AiProviderRegistry()
    registry.register(
        AiProviderDescriptor(
            provider_id="remote",
            interface_version="1.0",
            capabilities=frozenset({"generate"}),
            factory=factory,
            **declared,  # type: ignore[arg-type]
        )
    )
    return registry


def test_the_blocker_fires() -> None:
    """verifies: TOOL-AIF-030 (control: the tests below can fail)"""
    with pytest.raises(Blocked):
        Sender().respond(SOURCE)
    with pytest.raises(Blocked):
        socket.getaddrinfo("example.invalid", 443)


def test_ai_is_off_by_default(log) -> None:
    """verifies: TOOL-AIF-010"""
    built: list[str] = []
    with pytest.raises(AiDisabledError):
        open_session(_remote(built, recipient="Example AI"), log=log)
    assert built == []


@pytest.mark.parametrize(
    ("declared", "settings", "disclose"),
    [
        ({"recipient": "Example AI"}, AiSettings("remote"), print),
        ({}, AiSettings("remote", remote_enabled=True), print),
        ({"recipient": "Example AI"}, AiSettings("remote", remote_enabled=True), None),
        ({"recipient": "Example AI", "local": "yes"}, AiSettings("remote"), print),
    ],
    ids=["not-enabled", "no-recipient", "no-disclosure", "locality-not-true"],
)
def test_a_remote_provider_is_refused_before_it_is_built(log, declared, settings, disclose) -> None:
    """verifies: TOOL-AIF-030, TOOL-AIF-040"""
    built: list[str] = []
    with pytest.raises(RemoteNotEnabledError):
        open_session(_remote(built, **declared), settings, disclose=disclose, log=log)
    assert built == []


def test_resolving_a_remote_provider_directly_is_refused_too() -> None:
    """verifies: TOOL-AIF-030"""
    built: list[str] = []
    with pytest.raises(RemoteAiProviderError):
        _remote(built).resolve(
            "remote", required_capabilities={"generate"}, required_interface_version="1.0"
        )
    assert built == []


def test_what_is_sent_is_shown_first(log) -> None:
    """verifies: TOOL-AIF-040"""
    shown: list[tuple[str, str]] = []
    events: list[str] = []

    def disclose(to: str, data: str) -> None:
        events.append("shown")
        shown.append((to, data))

    session = open_session(
        _remote([], events, recipient="Example AI"),
        AiSettings("remote", remote_enabled=True),
        disclose=disclose,
        log=log,
    )
    assert events == []
    assert session.generate(SOURCE).code == "provider_failure"  # the blocked send
    assert events == ["shown", "sent"]
    ((to, data),) = shown
    assert to == "Example AI"
    assert json.loads(data) == log.records()[0]["request"]
    assert json.loads(data)["prompt"] == SOURCE
    assert log.records()[0]["recipient"] == "Example AI"


def test_nothing_is_sent_when_showing_it_fails(log) -> None:
    """verifies: TOOL-AIF-040"""

    def refuse(to: str, data: str) -> None:
        raise RuntimeError("declined")

    events: list[str] = []
    session = open_session(
        _remote([], events, recipient="Example AI"),
        AiSettings("remote", remote_enabled=True),
        disclose=refuse,
        log=log,
    )
    with pytest.raises(RuntimeError, match="declined"):
        session.generate(SOURCE)
    assert events == [] and log.records() == []


def test_the_fake_provider_is_local_and_deterministic(log) -> None:
    """verifies: TOOL-AIF-030, TOOL-AIF-050"""
    registry = AiProviderRegistry()
    registry.register(fake_provider())
    settings = AiSettings("fake")
    first = open_session(registry, settings, log=log).generate(SOURCE).value
    assert first == open_session(registry, settings, log=log).generate(SOURCE).value
    assert first != open_session(registry, settings, log=log).generate("other").value
    assert SOURCE not in str(first)


def test_a_normal_run_loads_no_ai_code(tmp_path: pathlib.Path) -> None:
    """verifies: TOOL-AIF-010"""
    code = f"""
import sys
sys.path[:0] = [{str(ROOT / "src")!r}, {str(ROOT)!r}, {str(ROOT / "tools")!r}]
from tests.e2e import run_chain
assert run_chain.main(["--out", {str(tmp_path)!r}]) == 0
print([m for m in sys.modules if m.startswith("ectt.aif")])
"""
    result = subprocess.run(
        [sys.executable, "-c", code], check=False, capture_output=True, text=True, timeout=240
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip().endswith("[]")

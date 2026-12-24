"""Nothing leaves the machine unless a remote provider is enabled (WP-AIF-03).

Verifies: TOOL-AIF-010, TOOL-AIF-030, TOOL-AIF-040, TOOL-AIF-050.

Tests in this process run with sockets and name resolution blocked, so any
connection fails. The "loads no AI code" test runs in a subprocess without that
block: it checks which modules load, not egress. No provider here is a real client.
"""

from __future__ import annotations

import pathlib
import socket
import subprocess
import sys

import pytest

from ectt.aif import (
    AiDisabledError,
    AiSettings,
    RemoteNotEnabledError,
    fake_provider,
    open_session,
)
from ectt.plg import AiProviderDescriptor, AiProviderRegistry

ROOT = pathlib.Path(__file__).resolve().parents[2]
SOURCE = "int secret_algorithm(void) { return 42; }"
ADDRESS = ("198.51.100.1", 443)  # TEST-NET-2: never routed


class Blocked(Exception):
    """A test tried to reach the network."""


def _blocked(*args: object, **kwargs: object) -> None:
    raise Blocked


@pytest.fixture(autouse=True)
def _no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("connect", "connect_ex", "sendto"):
        monkeypatch.setattr(socket.socket, name, _blocked)
    for name in ("create_connection", "getaddrinfo", "gethostbyname"):
        monkeypatch.setattr(socket, name, _blocked)


class Sender:
    """What a remote client would do: send the prompt over the network."""

    def generate(self, prompt: str) -> str:
        socket.create_connection(ADDRESS).sendall(prompt.encode())
        return "sent"


def _remote(built: list[str], **declared: object) -> AiProviderRegistry:
    def factory() -> object:
        built.append("factory")
        return Sender()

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
        Sender().generate(SOURCE)
    with pytest.raises(Blocked):
        socket.getaddrinfo("example.invalid", 443)


def test_ai_is_off_by_default() -> None:
    """verifies: TOOL-AIF-010"""
    built: list[str] = []
    with pytest.raises(AiDisabledError):
        open_session(_remote(built, recipient="Example AI"))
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
def test_a_remote_provider_is_refused_before_it_is_built(declared, settings, disclose) -> None:
    """verifies: TOOL-AIF-030, TOOL-AIF-040"""
    built: list[str] = []
    with pytest.raises(RemoteNotEnabledError):
        open_session(_remote(built, **declared), settings, disclose=disclose)
    assert built == []


def test_what_is_sent_is_shown_first() -> None:
    """verifies: TOOL-AIF-040"""
    shown: list[tuple[str, str]] = []
    session = open_session(
        _remote([], recipient="Example AI"),
        AiSettings("remote", remote_enabled=True),
        disclose=lambda to, data: shown.append((to, data)),
    )
    assert shown == []
    with pytest.raises(Blocked):
        session.generate(SOURCE)
    assert shown == [("Example AI", SOURCE)]


def test_nothing_is_sent_when_showing_it_fails() -> None:
    """verifies: TOOL-AIF-040"""

    def refuse(to: str, data: str) -> None:
        raise RuntimeError("declined")

    session = open_session(
        _remote([], recipient="Example AI"),
        AiSettings("remote", remote_enabled=True),
        disclose=refuse,
    )
    with pytest.raises(RuntimeError, match="declined"):
        session.generate(SOURCE)


def test_the_fake_provider_is_local_and_deterministic() -> None:
    """verifies: TOOL-AIF-030, TOOL-AIF-050"""
    registry = AiProviderRegistry()
    registry.register(fake_provider())
    settings = AiSettings("fake")
    first = open_session(registry, settings).generate(SOURCE)
    assert first == open_session(registry, settings).generate(SOURCE)
    assert first != open_session(registry, settings).generate("other")
    assert SOURCE not in first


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

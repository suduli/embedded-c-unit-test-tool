"""Credential storage through platform secure storage (WP-SEC-08).

Verifies: TOOL-SEC-110.

No test here reads or writes a real credential store: a memory backend is
injected, and the resolution tests replace the ``keyring`` module.
"""

from __future__ import annotations

import logging
import pathlib
import sys
import traceback
import types

import pytest

from ectt.sec.credentials import (
    CredentialStore,
    CredentialStoreError,
    CredentialStoreUnavailableError,
)

SECRET = "example-token-not-real-5f2c"


class MemoryBackend:
    def __init__(self) -> None:
        self.data: dict[tuple[str, str], str] = {}

    def set_password(self, service: str, username: str, password: str) -> None:
        self.data[service, username] = password

    def get_password(self, service: str, username: str) -> str | None:
        return self.data.get((service, username))

    def delete_password(self, service: str, username: str) -> None:
        del self.data[service, username]


class FailingBackend(MemoryBackend):
    def set_password(self, service: str, username: str, password: str) -> None:
        raise RuntimeError(f"could not store {password}")


def _backend(module: str, name: str, **attributes: object) -> object:
    return type(name, (), {"__module__": module, **attributes})()


def _fake_keyring(monkeypatch: pytest.MonkeyPatch, backend: object) -> None:
    module = types.ModuleType("keyring")
    module.get_keyring = lambda: backend  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "keyring", module)


def test_store_read_and_delete() -> None:
    """verifies: TOOL-SEC-110"""
    store = CredentialStore(MemoryBackend())
    assert store.get("remote-ai") is None
    store.set("remote-ai", SECRET)
    assert store.get("remote-ai") == SECRET
    store.delete("remote-ai")
    assert store.get("remote-ai") is None
    store.delete("remote-ai")


def test_secret_reaches_no_file_log_or_representation(
    tmp_path: pathlib.Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """verifies: TOOL-SEC-110"""
    monkeypatch.chdir(tmp_path)
    caplog.set_level(logging.DEBUG)
    store = CredentialStore(MemoryBackend())
    store.set("remote-ai", SECRET)
    store.get("remote-ai")
    store.delete("remote-ai")
    assert list(tmp_path.rglob("*")) == []
    assert SECRET not in caplog.text + repr(store) + "".join(capsys.readouterr())


def test_a_backend_failure_does_not_repeat_the_secret() -> None:
    """verifies: TOOL-SEC-110"""
    with pytest.raises(CredentialStoreError) as caught:
        CredentialStore(FailingBackend()).set("remote-ai", SECRET)
    shown = "".join(traceback.format_exception(caught.value))
    assert SECRET not in shown
    assert "RuntimeError" in str(caught.value)


@pytest.mark.parametrize(("name", "secret"), [("", SECRET), ("  ", SECRET), ("remote-ai", "")])
def test_empty_name_or_secret_is_refused(name: str, secret: str) -> None:
    """verifies: TOOL-SEC-110"""
    with pytest.raises(CredentialStoreError):
        CredentialStore(MemoryBackend()).set(name, secret)


def test_without_keyring_installed_it_refuses(
    tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """verifies: TOOL-SEC-110 (no plaintext fallback)"""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setitem(sys.modules, "keyring", None)
    with pytest.raises(CredentialStoreUnavailableError, match=r"ectt\[credentials\]"):
        CredentialStore()
    assert list(tmp_path.rglob("*")) == []


@pytest.mark.parametrize(
    "backend",
    [
        _backend("keyring.backends.fail", "Keyring"),
        _backend("keyring.backends.null", "Keyring"),
        _backend("keyrings.alt.file", "PlaintextKeyring"),
        _backend("keyring.backends.chainer", "ChainerBackend", backends=[]),
        _backend(
            "keyring.backends.chainer",
            "ChainerBackend",
            backends=[
                _backend("keyring.backends.SecretService", "Keyring"),
                _backend("keyrings.alt.file", "PlaintextKeyring"),
            ],
        ),
    ],
)
def test_a_backend_that_is_not_platform_storage_is_refused(
    monkeypatch: pytest.MonkeyPatch, backend: object
) -> None:
    """verifies: TOOL-SEC-110 (no plaintext fallback)"""
    _fake_keyring(monkeypatch, backend)
    with pytest.raises(CredentialStoreUnavailableError):
        CredentialStore()


@pytest.mark.parametrize(
    "backend",
    [
        _backend("keyring.backends.Windows", "WinVaultKeyring"),
        _backend("keyring.backends.macOS", "Keyring"),
        _backend(
            "keyring.backends.chainer",
            "ChainerBackend",
            backends=[_backend("keyring.backends.SecretService", "Keyring")],
        ),
    ],
)
def test_platform_storage_is_accepted(monkeypatch: pytest.MonkeyPatch, backend: object) -> None:
    """verifies: TOOL-SEC-110"""
    _fake_keyring(monkeypatch, backend)
    CredentialStore()


def test_a_broken_keyring_configuration_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    """verifies: TOOL-SEC-110"""

    def broken() -> object:
        raise ImportError("configured backend cannot be loaded")

    module = types.ModuleType("keyring")
    module.get_keyring = broken  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "keyring", module)
    with pytest.raises(CredentialStoreUnavailableError):
        CredentialStore()

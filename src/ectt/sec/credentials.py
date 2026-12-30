# implements: TOOL-SEC-110
"""Credential storage in platform secure storage (WP-SEC-08).

Secrets for optional remote services go to the operating system's store through
``keyring`` (optional extra ``credentials``). There is no other place to put
them: without the library, or when it resolves to anything that is not a known
platform store, the store refuses to open. Configuration keeps the credential's
name, never its value.

Satisfies: TOOL-SEC-110.
"""

from __future__ import annotations

from typing import Protocol

from ectt.sec.errors import CredentialStoreError, CredentialStoreUnavailableError

__all__ = [
    "CredentialBackend",
    "CredentialStore",
    "CredentialStoreError",
    "CredentialStoreUnavailableError",
]

_SERVICE = "ectt"

# An allowlist: keyring also discovers third-party backends, some of them plain files.
_PLATFORM_BACKENDS = frozenset(
    {
        "keyring.backends.Windows.WinVaultKeyring",
        "keyring.backends.macOS.Keyring",
        "keyring.backends.SecretService.Keyring",
        "keyring.backends.libsecret.Keyring",
        "keyring.backends.kwallet.DBusKeyring",
    }
)
_CHAINER = "keyring.backends.chainer.ChainerBackend"


class CredentialBackend(Protocol):
    def set_password(self, service: str, username: str, password: str) -> None: ...

    def get_password(self, service: str, username: str) -> str | None: ...

    def delete_password(self, service: str, username: str) -> None: ...


def _class_name(backend: object) -> str:
    return f"{type(backend).__module__}.{type(backend).__qualname__}"


def _platform_backend() -> CredentialBackend:
    try:
        import keyring
    except ImportError:
        raise CredentialStoreUnavailableError(
            'secure credential storage needs keyring; install it with: pip install "ectt[credentials]"'
        ) from None
    try:
        backend = keyring.get_keyring()
        name = _class_name(backend)
        # A chain writes to its first member that accepts, so every member must be a platform store.
        members = list(getattr(backend, "backends", ())) if name == _CHAINER else [backend]
    except Exception as error:  # noqa: BLE001 - keyring loads arbitrary configured backends
        raise CredentialStoreUnavailableError(
            f"the credential backend could not be loaded ({type(error).__name__})"
        ) from None
    if not members or any(_class_name(member) not in _PLATFORM_BACKENDS for member in members):
        raise CredentialStoreUnavailableError(
            f"no platform secure storage is available (found {name}); the credential is not stored"
        )
    return backend


class CredentialStore:
    """Named secrets held by the platform. An injected backend is used as given."""

    def __init__(self, backend: CredentialBackend | None = None) -> None:
        self._backend = backend if backend is not None else _platform_backend()

    def set(self, name: str, secret: str) -> None:
        self._check_name(name)
        if not secret:
            raise CredentialStoreError(f"the credential '{name}' has an empty value")
        try:
            self._backend.set_password(_SERVICE, name, secret)
        except Exception as error:  # noqa: BLE001 - backend messages may quote the secret
            raise self._failed("store", name, error) from None

    def get(self, name: str) -> str | None:
        self._check_name(name)
        try:
            return self._backend.get_password(_SERVICE, name)
        except Exception as error:  # noqa: BLE001
            raise self._failed("read", name, error) from None

    def delete(self, name: str) -> None:
        """Remove the credential; removing one that is not stored does nothing."""
        if self.get(name) is None:
            return
        try:
            self._backend.delete_password(_SERVICE, name)
        except Exception as error:  # noqa: BLE001
            raise self._failed("delete", name, error) from None

    @staticmethod
    def _check_name(name: str) -> None:
        if not name.strip():
            raise CredentialStoreError("a credential needs a non-empty name")

    @staticmethod
    def _failed(action: str, name: str, error: Exception) -> CredentialStoreError:
        return CredentialStoreError(
            f"could not {action} the credential '{name}' ({type(error).__name__})"
        )

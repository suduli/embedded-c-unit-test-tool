# WP-SEC-08: Analysis: credential storage via platform secure storage

2026-12-24 · Branch `feature/197-credential-storage`.

## Acceptance criteria

No package-specific criterion is recorded in PLAN-001 §5.4. Derived from TOOL-SEC-110 (method *T*):

- **AC-1:** secrets go only to platform secure storage (Windows Credential Manager, macOS
  Keychain, Secret Service, libsecret, KWallet).
- **AC-2:** with no such store, storing is refused. There is no file or plaintext fallback.
- **AC-3:** the secret does not appear in files, logs, representations or error text made by the
  store.

## Requirement, implementation, test evidence

| Requirement | Implementation | Test evidence |
|---|---|---|
| TOOL-SEC-110 | `src/ectt/sec/credentials.py` (`CredentialStore`, backend allowlist), errors in `sec/errors.py`, optional extra `credentials` | `tests/sec/test_credentials.py` |

## Dependency licences

Read from the PyPI metadata of the versions resolved on Windows: keyring 25.7.0 (MIT),
importlib_metadata 10.2.0 (Apache-2.0), zipp 4.1.2 (MIT), jaraco.classes 3.4.0 (MIT),
jaraco.context 6.1.2 (MIT), jaraco.functools 4.6.0 (MIT), more-itertools 11.2.1 (MIT),
lazy-importer 0.1.0 (Apache-2.0), pywin32-ctypes 0.2.3 (BSD-3-Clause), backports.tarfile 1.2.0
(MIT). Linux additions, latest releases, not installed here: SecretStorage (BSD-3-Clause), jeepney
(MIT), cryptography (Apache-2.0 OR BSD-3-Clause), cffi (MIT-0), pycparser (BSD-3-Clause).

## Honest limits

- No test and no run here wrote to or read from a real credential store. Backend resolution was
  observed once on Windows (`WinVaultKeyring`).
- macOS and Linux backends were not run.
- No caller stores a credential yet: there is no remote service and no command or window for it.
  Keeping secrets out of project files and reports must be tested again when a caller exists.

## Result

**PARTIAL**: the storage interface is implemented and tested with a memory backend.

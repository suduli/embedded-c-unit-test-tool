# WP-AIF-03: Analysis: data egress control (foundation, with parts of WP-AIF-01 and WP-AIF-02)

2026-12-24 · Branch `feature/146-provider-seam`.

## Acceptance criteria

No package-specific criterion is recorded in PLAN-001 §5.4. Derived from the SRS:

- **AC-1 (TOOL-AIF-010):** AI is off by default; an ordinary run loads no `ectt.aif` code.
- **AC-2 (TOOL-AIF-030):** a provider that does not declare itself local is refused, before it is
  built, unless remote use is enabled for the session.
- **AC-3 (TOOL-AIF-040):** the recipient and the exact prompt are shown before it is sent; if
  showing fails, nothing is sent.
- **AC-4 (TOOL-AIF-050):** local and remote providers are used through one call.

## Requirement, implementation, test evidence

| Requirement | Implementation | Test evidence (`tests/aif/test_egress.py`, sockets and DNS blocked) |
|---|---|---|
| TOOL-AIF-010 | `ectt/aif/session.py` (`AiSettings`) | `test_ai_is_off_by_default`, `test_a_normal_run_loads_no_ai_code` |
| TOOL-AIF-030 | `open_session`; `AiProviderDescriptor.local` | `test_a_remote_provider_is_refused_before_it_is_built`, `test_the_blocker_fires` |
| TOOL-AIF-040 | `AiSession.generate`, `recipient` | `test_what_is_sent_is_shown_first`, `test_nothing_is_sent_when_showing_it_fails` |
| TOOL-AIF-050 | `AiProvider.respond`; `ectt/aif/fake.py` | `test_the_fake_provider_is_local_and_deterministic` |

## Honest limits

- A third-party provider that declares itself local and connects anyway is not stopped. The gate is
  not a network sandbox.
- No user interface or command exists: the disclosure is a callback that a caller must supply.
- TOOL-AIF-020 is not met: the fake provider is not a model.
- Since `feature/149-ai-foundation`: bounds, typed decisions, rejection records and provenance exist
  (see WP-AIF-04-analysis.md), the provider call is `respond`, and `AiProviderRegistry.resolve()`
  refuses a remote provider without `allow_remote`. That flag shows nothing to the user; only
  `open_session` does.
- CMP-AIF depends on CMP-PLG in the design register, as TOOL-AIF-260 requires.

## Result

**PARTIAL.**

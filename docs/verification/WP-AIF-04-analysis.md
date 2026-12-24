# WP-AIF-04: Analysis: validation, provenance, bounds and typed decisions (WP-AIF-05, 06, 14, 15 too)

2026-12-24 · Branch `feature/149-ai-foundation`. Engine level only, exercised with the built-in fake
provider. No model, no network, no command or window.

## Requirement, implementation, test evidence

| Requirement | Implementation | Test evidence (`tests/aif/`) | State |
|---|---|---|---|
| TOOL-AIF-070 | `ectt/aif/artifacts.py` (`validated_case`, the `ectt.atg` gate plus a coverage gain) | `test_artifacts.py` with a stub port | PARTIAL |
| TOOL-AIF-210 | `ProvenanceLog` validation records, `counts()` | `test_a_case_that_fails_the_gate_is_rejected_and_counted` | met for the `ectt.aif` features, where a failed call is also a rejection; a direct `AiSession.generate` caller records its own |
| TOOL-AIF-080 | `TestCaseOrigin` author `ai`, model, `generated_at`; copies stay marked | `test_a_validated_case_carries_its_origin`, `test_copying_an_ai_case_keeps_its_origin` | PARTIAL |
| TOOL-AIF-090 | `ProvenanceLog.review`, only for a request with an accepted artifact | `test_a_review_names_a_user_and_is_a_new_record` | PARTIAL |
| TOOL-AIF-160, 180, 190 | the request recorded before sending, then the attempt with parameters, model id and version | `test_a_good_reply_is_recorded_with_what_made_it`, `test_nothing_is_sent_when_the_request_cannot_be_recorded` | met in the engine |
| TOOL-AIF-150 | `AiSettings.max_seconds`, `max_tokens` | the timeout and budget tests in `test_bounds.py` | met, see limits |
| TOOL-AIF-220, 230 | `AiSession.decide`, a session per role | the decision tests | met in the engine |
| TOOL-AIF-250, 260 | one `respond` contract through `AiProviderRegistry`; no vendor import in `src` | `test_one_adapter_meets_the_contract_declared_local_or_remote`, `test_no_code_imports_a_vendor_sdk` | PARTIAL |

## Honest limits

- TOOL-AIF-250/260: only one adapter has been run. The "remote" case is the same fake with its
  locality flag changed, while ADR-008 asks for two different adapters before interchangeability is
  claimed.
- No product code composes a real `TestValidationPort`, so no AI proposal has been compiled by a
  compiler. The gate is tested with a stub port.
- No report renderer shows the AI mark, the model or the review state (TOOL-AIF-080, 090): the report
  model's test entries carry no origin.
- A review in the provenance log does not change the case file, and `confirm_expected` on a case does
  not record who confirmed it.
- Tokens are estimated as four bytes each; no tokenizer is bundled.
- An overdue provider thread is abandoned, not stopped. There is no cancellation or revocation, and
  adapter discovery from SDD-002 §10.1 (versions, model, limits) is not built.
- The log has one writer at a time. It is appended to, not tamper evident.
- The CSV interchange cannot carry `generated_at`; export reports the loss.

## Result

**PARTIAL.**

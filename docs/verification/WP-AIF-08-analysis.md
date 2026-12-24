# WP-AIF-08: Analysis: AI proposals and evidence exclusion (WP-AIF-09 to 13 too)

2026-12-24 · Branch `feature/153-ai-features`. Engine level only, exercised with the built-in fake
provider. No model, no network, no command or window.

## Requirement, implementation, test evidence

| Requirement | Implementation | Test evidence | State |
|---|---|---|---|
| TOOL-AIF-060 | `ectt/aif/features.py` `propose_cases` | `tests/aif/test_features.py` | PARTIAL: stub port only |
| TOOL-AIF-110 | `propose_stub_body` | same | PARTIAL: the compile-and-run check is the caller's |
| TOOL-AIF-120 | `explain_failure` | same | met in the engine |
| TOOL-AIF-140 | `propose_naming` | same | PARTIAL: proposes only; a case has no name field to apply it to |
| TOOL-AIF-130 | `propose_links`, `confirm_link` | same | met in the engine |
| TOOL-AIF-100 | `ectt/rep/certification.py` `exclude_ai` | `tests/rep/test_certification.py` | PARTIAL |

## Honest limits

- The stub body check refuses unbalanced braces, preprocessor lines, digraphs, trigraphs, raw strings
  and line splices. It does not expand macros, so a macro from the unit's own headers that holds a brace is
  not seen.
- Expected values and stub call counts in a proposed case are dropped. Stub return values and output
  parameters are kept: they are inputs to the run.
- Nothing is usable from the CLI or window, and no reply from a real model has been parsed.
- The exclusion mode is off unless the caller selects it. No command builds a certification report
  yet; one that does should select it by default (ADR-008 section 5.1).
- The mode knows test origins only. A requirement link proposed by AI and confirmed by a user is not
  marked in the association set, and an AI-written stub body does not mark the tests that used it.
- A naming proposal and an explanation are not stored in any project file or report.

## Result

**PARTIAL.**

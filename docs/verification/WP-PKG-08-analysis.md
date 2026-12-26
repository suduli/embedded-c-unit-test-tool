# WP-PKG-08: Analysis: separable restrictively-licensed optional components

2026-12-24 · Branch `feature/176-optional-components`.

## Acceptance criteria

No package-specific criterion is recorded in PLAN-001 §5.4. Derived from TOOL-LIC-070 (method *I*):

- **AC-1:** PySide6 (LGPL), the optional component with a restrictive licence, is an optional extra,
  not a core dependency.
- **AC-2:** no code outside `ectt.gui` imports it, or imports the window package.
- **AC-3:** with it absent, every other module imports and the analysis-to-report chain gives the
  committed analysis output.
- **AC-4:** starting the window without it prints how to install it and no traceback.

## Requirement, implementation, test evidence

| Requirement | Implementation | Test evidence |
|---|---|---|
| TOOL-LIC-070 | `pyproject.toml` `gui` extra; the guarded import in `src/ectt/gui/__main__.py` (both already present) | `tests/core/test_optional_components.py` (five tests) |

The import test and the AST test were seen to fail with a temporary `import PySide6` in `ectt.core`.

## Honest limits

- PySide6 is blocked by an import hook. No environment built without it was installed and run.
- The chain check runs analysis, coverage reading, merge and reports, not a compiler or harness run.
- GPL tools run as separate programs (TOOL-LIC-020) are not covered here.
- Licence checking of the dependency set belongs to WP-PKG-07 and is not part of this change.

## Result

Inspection evidence recorded; TOOL-LIC-070 review on the issue is still open.

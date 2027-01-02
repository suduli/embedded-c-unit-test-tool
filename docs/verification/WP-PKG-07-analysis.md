# Verification Analysis Note — WP-PKG-07 (Licence Policy, Process Isolation and Enforcement)

Analysis evidence for TOOL-LIC-010 to 060. All six are verified by inspection. Status: **implemented** with the limits
below. Executor: Claude, 2026-12-24. Work item: #175. This note does not close the work package.

| requirement | evidence |
|---|---|
| LIC-010 permissive licence | `LICENSE` (Apache-2.0), `LICENSEES` |
| LIC-020 copyleft only as separate processes | `docs/user/licensing.md`; `tests/core/test_gui_banned_imports.py`; the licence check denies GPL Python packages |
| LIC-030 software bill of materials | the SBOM command of #190; not changed here |
| LIC-040 generated code carries no obligation | `LICENSEES` "Generated files", `LICENSES/MIT-0.txt` |
| LIC-050 nothing bundled forbids commercial use | bundled fonts are OFL-1.1 (`LICENSES/`); non-commercial licences are denied by the check |
| LIC-060 automatic check | `tools/licence_check.py`, run in `tests.yml` on the environment and on the built wheel; `tests/tools/test_licence_check.py` |

## Limits

- The wheel check judges licence metadata as the packages declare it. It does not read the files inside them: PySide6
  declares LGPL for wheels that also hold GPL-only Qt modules, which only the banned-import test keeps out.
- Platform markers are evaluated on the machine that runs the check (Linux and Windows in CI).
- Data files and bundled assets are not scanned; LIC-050 for them rests on inspection.
- The portable build (WP-PKG-01) will bundle components; its contents need their own check.

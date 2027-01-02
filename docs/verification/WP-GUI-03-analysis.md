# Verification Analysis Note — WP-GUI-03 (Integration Scope Creation and Dependency Preview)

Analysis evidence for TOOL-UIX-080. Status: **PARTIAL**. Scope creation and the preview work and are tested; the step
from a saved scope to an integration environment is not tested through the window.
Executor: Claude, 2026-12-24. Work item: #304 (TASK-016). Code state: commit `9a45e2a`. Landed in `1c132ac` (#468).

| Requirement ID | Summary Statement | Implementation Reference | Verification Evidence | Status |
|---|---|---|---|---|
| **TOOL-UIX-080** (M, T) | Create an integration test environment by selecting multiple source files into one test scope, and show the internal/external dependency classification before the environment is built | `src/ectt/gui/scopepanel.py`, `src/ectt/gui/scopes.py`, `src/ectt/ing/scopepreview.py` (`preview_scope`), `src/ectt/prj/scopes.py`, `src/ectt/cli/scope_commands.py` | Selection, preview and save: `tests/gui/test_window.py::test_the_scope_tab_previews_and_saves`, `::test_save_follows_the_project_the_ticks_and_the_name`, `tests/gui/test_scopes_model.py::test_loading_lists_units_ticking_changes_the_preview_and_saving_writes_the_scope` (preview, and a save that is refused for members outside the source roots), `::test_a_scope_of_ticked_units_is_saved_and_listed` (successful save), `tests/cli/test_scope_commands.py::test_preview_then_create_then_list`. Classification: `tests/ing/test_scopepreview.py::test_calls_are_classified_against_the_chosen_members`, `::test_choosing_fewer_members_moves_a_call_to_external`, `::test_a_static_function_of_another_member_does_not_satisfy_a_call`, `::test_duplicate_definitions_are_reported_with_both_members`, `::test_an_unknown_member_is_reported_not_guessed`. Scope storage: `tests/prj/test_scopes.py::test_a_scope_is_written_canonically_and_read_back`, `tests/prj/test_environments.py::test_a_scope_environment_round_trips` (engine store only, not the window). | **PARTIAL** |

## Exit criterion mapping

PLAN-001 §5.4 has no row for `WP-GUI-03`, and its §5.5 row records no exit criterion. The only recorded
acceptance line found is in EXEC-PLAN-001: "Every owned requirement is verified by its Appendix A method (T×1;
techniques: EQUIVALENCE PARTITIONING) and the exit evidence is recorded; full gate green."

| Criterion element | Evidence | Status |
|---|---|---|
| Requirement verified by test | Table above | **PARTIAL** |
| Equivalence partitioning | Intra-scope, external, static, duplicate and unanalysed cases are tested; the cited tests do not write down or label partitions | **PARTIAL** |
| Exit evidence recorded | This note | met |
| Full gate green | Not run for this note | **NOT CHECKED** |

## Test run

Windows 11, Python 3.11, 2026-12-24, GCC 14.2.0 (MinGW-W64), Qt offscreen, on an export of commit `9a45e2a`.

| File | Passed | Skipped |
|---|---|---|
| `tests/gui/test_scopes_model.py` | 4 | 0 |
| `tests/gui/test_window.py` (shared with other packages) | 25 | 0 |
| `tests/ing/test_scopepreview.py` | 6 | 0 |
| `tests/cli/test_scope_commands.py` | 4 | 0 |
| `tests/prj/test_scopes.py` | 12 | 0 |
| `tests/prj/test_environments.py` | 30 | 2 |
| **Total** | **81** | **2** |

Both skips are symbolic-link refusal tests in the environment store ("no symlink privilege").

## Honest limits

- Units are chosen from an analysis file written by `analyze`, not picked as raw source files.
- Only function calls are classified. Global variables that one member uses and another defines, or that nothing in
  the scope defines, do not appear in the preview. Indirect calls are counted but not resolved.
- Saving creates a scope. An environment is a second step on the Project tab, where the scope name is typed by hand;
  no window test does the whole chain.
- A Tree-tab run builds each member unit on its own (`build-run` gets no `--sources`), so the window does not build
  the scope linked together.
- The preview tests use very small synthetic C units, at most two in one scope. No check against a real multi-file
  project was made for this note.
- The file picker is not exercised by tests. The window was not driven by hand.

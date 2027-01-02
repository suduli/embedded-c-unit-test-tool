# Verification Analysis Note — WP-GUI-02 (Project and Environment Management Workflow)

Analysis evidence for TOOL-UIX-060, -070 and -100. Status: **all three requirements PARTIAL**.
Executor: Claude, 2026-12-24. Work item: #304 (TASK-016). Code state: commit `9a45e2a`.
Landed in `d398c0f` (#466, engine side) and `95f2919` (#467, Project tab).

| Requirement ID | Summary Statement | Implementation Reference | Verification Evidence | Status |
|---|---|---|---|---|
| **TOOL-UIX-060** (M, T) | Create, open, save and close a test project that references user source without copying or modifying it | `src/ectt/gui/projectpanel.py` (`ProjectPanel`), `src/ectt/gui/environments.py` (`ProjectSession`), `src/ectt/prj/project.py` (`Project`), `src/ectt/cli/project_commands.py` | `tests/gui/test_environments_model.py::test_create_open_close_and_edit_a_project_with_two_environments`, `tests/gui/test_window.py::test_the_project_tab_creates_edits_ticks_and_deletes`, `tests/cli/test_environment_commands.py::test_create_open_edit_select_and_delete_through_the_commands`, `tests/prj/test_project.py::test_project_location_guards` (a project file cannot be written inside a source root). There is no separate Save: each action writes its file at once. No test checks that user source is unchanged after this workflow. | **PARTIAL** |
| **TOOL-UIX-070** (M, T) | Guided environment creation collecting source selection or scope, compiler configuration, target, coverage kind, framework back-end | `src/ectt/gui/projectpanel.py` (`EnvironmentDialog`), `src/ectt/prj/environments.py` | `tests/gui/test_window.py::test_the_environment_dialog_round_trips_its_form`, `tests/gui/test_environments_model.py::test_dropdowns_offer_exactly_the_engine_vocabulary`, `::test_form_builds_the_command_the_engine_expects`, `::test_a_refusal_shows_the_engine_reason_and_leaves_the_project_alone`, `tests/prj/test_environments.py::test_source_selection_rules`, `::test_refusals_name_every_problem_at_once`, `::test_a_scope_environment_round_trips` (engine store only). The window tests leave the scope field empty, so entering a test scope through the dialog is not tested. | **PARTIAL** |
| **TOOL-UIX-100** (S, T) | Manage multiple environments in one project and execute across a selected subset | `src/ectt/prj/environments.py` (`list_environments`, `select_environments`), `src/ectt/gui/projectpanel.py` (tick boxes, Check selection), `src/ectt/gui/treepanel.py` and `treemodel.py` (`plan_runs`, later work) | Managing: `tests/gui/test_environments_model.py::test_ticked_subset_is_checked_by_the_engine_and_a_bad_one_refuses_all`, `tests/prj/test_environments.py::test_selection_is_fail_closed_and_ordered`, `tests/cli/test_environment_commands.py::test_an_empty_selection_is_refused_not_turned_into_a_full_listing`. Executing: the ticked subset is only checked, never run. Running goes through multi-selection of environment nodes on the Tree tab; no test runs two or more environments (`tests/gui/test_results_model.py::test_a_selection_runs_each_test_once` and `tests/gui/test_tree_model.py::test_what_running_each_level_means` use one runnable environment). | **PARTIAL** |

## Exit criterion mapping

PLAN-001 §5.4 has no row for `WP-GUI-02`, and its §5.5 row records no exit criterion. The only
recorded acceptance line found is in EXEC-PLAN-001: "Every owned requirement is verified by its Appendix A method
(T×3; techniques: EQUIVALENCE PARTITIONING) and the exit evidence is recorded; full gate green."

| Criterion element | Evidence | Status |
|---|---|---|
| Each requirement verified by test | Table above | **PARTIAL** (UIX-060, UIX-070, UIX-100) |
| Equivalence partitioning | Valid and invalid input classes are tested; the cited tests do not write down or label partitions | **PARTIAL** |
| Exit evidence recorded | This note | met |
| Full gate green | Not run for this note | **NOT CHECKED** |

## Test run

Windows 11, Python 3.11, 2026-12-24, GCC 14.2.0 (MinGW-W64), Qt offscreen, on an export of commit `9a45e2a`.
Whole files that hold the cited tests:

| File | Passed | Skipped |
|---|---|---|
| `tests/gui/test_environments_model.py` | 6 | 0 |
| `tests/gui/test_window.py` (shared with other packages) | 25 | 0 |
| `tests/gui/test_results_model.py` | 4 | 0 |
| `tests/gui/test_tree_model.py` | 11 | 0 |
| `tests/prj/test_environments.py` | 30 | 2 |
| `tests/prj/test_project.py` | 6 | 0 |
| `tests/cli/test_environment_commands.py` | 5 | 0 |
| **Total** | **87** | **2** |

Both skips are symbolic-link refusal tests ("no symlink privilege"); that behaviour was not verified on this machine.

## Honest limits

- The **New** button calls `create_project` with a folder only. The button asks for neither a name nor source roots,
  so the name defaults to the folder name and `source_roots` is empty, and the guard against writing inside a source root has no root to protect. The window
  test passes source roots directly and does not go through the button.
- "Compiler configuration" is a choice of toolchain name (`gcc`, `clang`, `msvc`) only. The environment holds no
  flags, include paths or defines.
- The form is one dialog, not a multi-step wizard. The scope is typed by name; the dialog does not list the
  project's scopes.
- The window can run only `gcc` host environments. The framework choice is stored, but the Tree run does not pass it
  to `generate-harness` or `build-run`.
- The Project tab does not offer to discard comments, so it cannot update an environment file that contains them.
- `docs/user/gui.md` still says that running across the ticked subset "arrives with the execution package". That
  package has landed, and the ticks still do not drive a run.
- Folder pickers, the dialog's OK/Cancel path and the delete confirmation are not exercised by tests. The window was
  not driven by hand.

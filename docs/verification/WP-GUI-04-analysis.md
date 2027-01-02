# Verification Analysis Note — WP-GUI-04 (Build Progress and Navigable Compiler Diagnostics)

Analysis evidence for TOOL-UIX-090. Status: **PARTIAL**. Diagnostics are navigable on the Build tab; that tab builds one
unit's harness rather than an environment, and it shows only that the build is busy.
Executor: Claude, 2026-12-24. Work item: #304 (TASK-016). Code state: commit `9a45e2a`. Landed in `b1457b4` (#470).

| Requirement ID | Summary Statement | Implementation Reference | Verification Evidence | Status |
|---|---|---|---|---|
| **TOOL-UIX-090** (M, T) | Display environment build progress and, on failure, the responsible compiler diagnostics, navigable to the offending source location | `src/ectt/bld/diagnostics.py`, `src/ectt/cli/build_run.py` (`structured_diagnostics`), `src/ectt/gui/build.py`, `src/ectt/gui/buildpanel.py` | Window, real GCC build: `tests/gui/test_window.py::test_the_build_tab_runs_shows_diagnostics_and_opens_the_line`; cancel and close of a hanging test, real GCC: `::test_cancel_and_close_stop_the_running_test_too`; refused, crashed and cancelled messages, injected output without a build: `::test_the_build_tab_reports_a_refused_command_a_crash_and_a_cancel`. Model: `tests/gui/test_build_model.py::test_the_command_is_build_run_with_only_the_filled_options`, `::test_a_report_gives_the_outcome_and_structured_diagnostics`, `::test_the_source_of_a_diagnostic_is_read_relative_to_the_root`. Parser and command: `tests/bld/test_diagnostics.py::test_gcc_lines_become_diagnostics_and_excerpts_are_skipped`, `::test_linker_lines_with_and_without_a_line_number`, `::test_real_gcc_output_for_a_syntax_error_and_an_unresolved_symbol`, `::test_real_tool_lines`, `::test_a_failed_build_always_has_an_error`, `tests/cli/test_build_run.py::test_a_failed_build_reports_the_location_a_front_end_reads`, `::test_a_diagnostic_under_a_non_ascii_path_can_be_opened` | **PARTIAL** |

## Exit criterion mapping

PLAN-001 §5.4 has no row for `WP-GUI-04`, and its §5.5 row records no exit criterion. The only recorded
acceptance line found is in EXEC-PLAN-001: "Every owned requirement is verified by its Appendix A method (T×1;
techniques: EQUIVALENCE PARTITIONING) and the exit evidence is recorded; full gate green."

| Criterion element | Evidence | Status |
|---|---|---|
| Requirement verified by test | Table above | **PARTIAL** |
| Equivalence partitioning | Compiler, linker, tool and unrecognised lines are tested; the cited tests do not write down or label partitions | **PARTIAL** |
| Exit evidence recorded | This note | met |
| Full gate green | Not run for this note | **NOT CHECKED** |

## Test run

Windows 11, Python 3.11, 2026-12-24, GCC 14.2.0 (MinGW-W64), Qt offscreen, on an export of commit `9a45e2a`.

| File | Passed | Skipped |
|---|---|---|
| `tests/gui/test_window.py` (shared with other packages) | 25 | 0 |
| `tests/gui/test_build_model.py` | 3 | 0 |
| `tests/bld/test_diagnostics.py` | 25 | 0 |
| `tests/cli/test_build_run.py` | 19 | 0 |
| **Total** | **72** | **0** |

## Honest limits

- The Build tab does not take an environment: the user types the project root, unit, harness folder and output folder.
- Progress is a busy bar and the elapsed seconds. No stage or percentage is shown, although `build-run --progress`
  now exists (used by the Tree tab).
- A build that fails from a Tree-tab run shows the command's output in that tab's console, with no diagnostics table
  and no navigation.
- The Build tab makes a text field for every `build-run` argument, including the flags `--coverage` and `--progress`.
  Text typed in those two fields is silently ignored (read from the code; no test covers it).
- Only GCC/Clang-style and GNU linker lines are parsed. MSVC output has no parser pattern, and `build-run` uses host
  GCC only.
- A linker diagnostic without a line number opens the file with no line highlighted. A diagnostic that names no
  file (for example `ld returned 1 exit status`) opens nothing.
- The window test opens a diagnostic by calling `open_diagnostic`. No test clicks or selects a row of the
  diagnostics table (the wiring was read in the code).
- The window was not driven by hand.

# Verification Analysis Note — WP-GUI-07 (Console Pane Reproducing Engine Commands)

Analysis evidence for the requirement PLAN-001 §5.5 allocates to WP-GUI-07, read at commit `9a45e2a`.
SRS-001 gives it the verification method *T* (test). **Result: PARTIAL.**

| Requirement ID | Summary Statement | Status | Implementation Reference | Argument and test evidence |
|---|---|---|---|---|
| **TOOL-UIX-240** | A console pane displays the engine commands executed on the user's behalf, so that any GUI action can be reproduced from the command line | **PARTIAL** | `src/ectt/gui/commandlog.py`, `src/ectt/gui/consolepane.py`, `src/ectt/gui/engine.py` (`call`), `LOG.begin` in `treepanel.py`, `buildpanel.py`, `window.py` | **Recording:** `tests/gui/test_console_log.py::test_an_engine_call_is_recorded_with_its_argv_and_its_exit`, `::test_a_call_the_parser_rejects_is_recorded_as_raised_and_still_raises`, `::test_nothing_in_the_window_starts_a_command_outside_the_log` (static check over `src/ectt/gui/*.py`).<br><br>**Reproduction:** `::test_the_line_run_from_another_directory_gives_the_same_answer`, `::test_a_windows_line_splits_back_into_the_same_arguments`, `::test_the_status_lines_are_comments_so_a_pasted_tab_runs_only_commands`.<br><br>**Pane:** `tests/gui/test_console_pane.py::test_the_pane_shows_an_engine_call_as_a_line_to_paste_and_its_exit`, `::test_commands_run_before_the_tab_was_built_are_listed_too`, `::test_a_run_that_cannot_start_is_recorded_as_failed_and_the_window_is_usable_again`, `::test_a_crashed_run_is_listed_as_crashed_not_as_an_exit_code`.<br><br>**NOT MET:** a listed command that carries a JSON argument does not reproduce the action when pasted into Windows PowerShell (below). |

## Exit criterion mapping

PLAN-001 §5.4 records **no package-specific exit criterion** for WP-GUI-07. The package is judged against its
§5.5 requirement. The §6.5 P2 gate includes "the console pane reproduces actions as CLI invocations".

| Criterion element | Evidence | Status |
|---|---|---|
| Console pane reproduces actions as CLI invocations (§6.5 P2 element) | rows above | **PARTIAL** |
| Full gate green | not run for this note | not checked |

## Defect found: JSON arguments do not paste into Windows PowerShell

The window passes JSON values for `--members`, `--edits`, `--remove`, `--sources`, `--source-roots`, `--names`
and the case selection of a run. Lines produced by `runnable_line(..., windows=True)` with `--members`,
`--sources` and `--edits` JSON values were run on 2026-12-24 with the module replaced by an argument printer:

- Windows PowerShell 5.1: all three arrived split and altered.
- `cmd.exe`: all three arrived unchanged.

`docs/user/gui.md` says copying the tab into PowerShell runs the commands, and attributes the `"` limitation to
`cmd.exe`; neither holds for these values. No test pastes into a shell: the Windows quoting test reads the line
with `CommandLineToArgvW`. PowerShell 7 was not tried.

## Test run

Windows 11, Python 3.11.13, `QT_QPA_PLATFORM=offscreen`, 2026-12-24, clean worktree at `9a45e2a`:
**23 passed, 1 skipped** — `tests/gui/test_console_log.py` (15 passed, 1 skipped: POSIX quoting),
`tests/gui/test_console_pane.py` (8 passed).

## Honest limits

- POSIX quoting was **not verified** in this run (skipped on Windows).
- Documented in `docs/user/gui.md`: a Windows value containing `"`, `%` or `$` does not paste exactly (for `"`
  see the defect above); an
  interpreter path with a space needs `&` in PowerShell; `cmd.exe` reports the outcome comment lines as errors.
- Not every GUI action is an engine command. "Save report" writes its file from the window: the console shows the
  `project-tree --node` query, not the file write. "Open HTML report" is not logged. A paste therefore does not
  reproduce those two effects.
- The history is session-only and keeps the most recent 5000 commands.
- The static check recognises process starts by method name; it is not a proof that no other path exists.
- The paste behaviour is tested by argument splitting and a subprocess run of the `version` command, not by pasting
  into an interactive terminal. The probe above ran script files, not an interactive paste.

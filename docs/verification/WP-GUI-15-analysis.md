# Verification Analysis Note — WP-GUI-15 (debugger launch)

Analysis evidence for TOOL-UIX-230 and TOOL-EXE-070. Status: **implemented for test cases**, with the limits listed
below. Work item: #138.

The front-end is the default of owner decision D9 for SRS-001 open question 9: the system `gdb` or `lldb` in an
external console on the built harness, and a VS Code `launch.json`. There is no debugger inside the window.

## Acceptance criteria

PLAN-001 records none for this package; these are taken from TOOL-UIX-230, TOOL-EXE-070 and D9. Tests are in
`tests/gui/test_debugger_launch.py`.

| # | criterion | evidence |
|---|---|---|
| 1 | Execution stops at entry to the function under test, for the chosen test case only | `test_the_command_stops_in_the_function_under_test_for_the_chosen_case_only` (real gdb) |
| 2 | Started from the application | `test_the_tree_opens_the_debugger_on_the_chosen_case` (the console opener is replaced) |
| 3 | The command is available from the command line | `debug-prepare`; every test above goes through it |
| 4 | A VS Code `launch.json` in the results folder, and no file of the user's replaced | `test_the_launch_json_breaks_in_the_function_and_never_replaces_an_edited_one` |
| 5 | Argument lists, never a shell | `test_the_console_is_opened_with_an_argument_list`, `test_lldb_gets_an_argument_list_of_its_own` |
| 6 | Paths with spaces and accented characters | the `a é ü` case of criterion 1; the project folder of every test holds a space |
| 7 | A missing debugger says what to do | `test_a_missing_debugger_says_what_to_do` |
| 8 | The debugger the window starts is on the Console tab, to be run again (TOOL-UIX-240) | `test_the_console_is_opened_with_an_argument_list` |
| 9 | Debugging a unit before its first run leaves **Run** working | `test_the_tree_opens_the_debugger_on_the_chosen_case` |
| 10 | A harness that **Run** builds without generating it again can be debugged too | `test_the_tree_debugs_a_harness_that_is_not_generated_again` |

## Limits

- A hand-written test does not record the function it tests, so it stops at the start of the test unless
  `--function` names one. The window has no field for that.
- A `--function` that the program does not have is not noticed: gdb does not stop for it.
- On Windows, MinGW gcc and gdb cannot open paths with characters outside the system's code page. Under accented
  paths gdb finds sources through the unit's and the harness's folders only.
- lldb was not run: only its argument list is checked.
- The `launch.json` was not opened in VS Code. Its gdb setup command was replayed through gdb's machine interface.
- The `gdb.exe` of some MinGW builds (the one on the Windows CI runner) passes its arguments on unquoted, so gdb
  gets its commands from a script file and no argument holds a space. The real-gdb tests passed against such a gdb
  only in CI.
- The console itself was not opened by a test, nor on Linux or macOS. Without a known terminal, macOS included, the
  window shows the command to copy.

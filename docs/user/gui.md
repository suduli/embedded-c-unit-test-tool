# Desktop application (first shell)

Install the optional extra and open the window:

```
pip install "ectt[gui]"
python -m ectt.gui
```

The window lists every engine operation. Pick one, fill in its arguments (required ones are marked `*`), and the
command line it stands for is shown under the form. **Run** starts that same command in a separate process and
the console shows its output and exit code, so the window stays responsive and nothing can be done in the window
that the command line cannot do.

This is the application shell only (WP-GUI-01). Project management, results, coverage and the editors arrive with
the other GUI packages. Packaging as an installer is separate (WP-PKG, SPIKE-03).

## Project tab

The **Project** tab creates or opens a project (a folder with the project file; your source is referenced in place and never
changed) and manages its environments. An environment is a named build set-up: source files (one per line) or a test
scope, the compiler (`gcc`, `clang`, `msvc`), the target (`host`, `embedded`), the coverage kind (`none`, `line`,
`branch`, `mcdc`) and the test framework (`unity`, `cmocka`). Each button runs the matching command (`project-create`,
`project-show`, `environment-create`, `environment-update`, `environment-delete`, `environment-list`), so a refusal shows
the same reason a terminal prints. Tick several environments and press **Check selection** to have the engine confirm
that all of them are usable; one that is not refuses the whole selection and names every problem. Running across the
ticked subset arrives with the execution package (WP-GUI-06).

## Scope tab

The **Scope** tab turns several source files into one test scope and shows the consequence before anything is built.
Choose an analysis file (written by `analyze`), tick two or more of its units, and the preview lists what those units
would link from each other, which calls need a stub and who makes them, calls into system headers (never stubbed),
the number of indirect calls through function pointers, and symbol conflicts such as the same function defined in two
units. The preview is recomputed with every tick. **Save scope** writes
`scopes/<name>.scope` in the open project (`scope-create`); the unit names must be project-relative and inside the
project's source roots. Environments name a scope in the Project tab.

## Tree tab

The **Tree** tab shows the open project as project, environment, unit, function and test case (`project-tree`). Press
**Load tree**; give an analysis file to add the functions that have no tests yet, to mark sources changed since the
analysis, and so that a harness can be generated. Each row shows its pass, fail, error, timeout and not-run counts,
line coverage and a **stale** mark; [`project-tree`](commands.md#project-tree) states how each is worked out.

**Search by name**, **status** and **Coverage below %** filter the tree and keep the parents of every match.

- **Run tests** runs the selected nodes (Ctrl+click or Shift+click for several): every test of the units under a
  project, environment or unit, and only its own tests for a function or a case, each once. Only highlighted rows run: a row that a search or filter hides is no longer selected. A bar shows the tests done
  out of the total, and the line under it the test now running or that a build is in progress. It runs `generate-harness` and then `build-run`, one unit at a time, and reloads the
  tree. Only environments with a host target and the `gcc` toolchain can be run. A unit that needs stubs must have its
  harness generated once on the command line with `--stubs`; the window reuses them afterwards. When generating
  again is refused, the harness that is there is built, and the console says so. A unit whose cases are
  spread over several `.tests` files, or share a file with another unit, is not run. **Cancel** stops the run, as does
  closing the window. Coverage is measured when the environment asks for it.
- **Open file** shows the node's source or `.tests` file, read only.
- **Edit tests** opens the cases of a function, or of a generated case, on the Test cases tab.
- **Save report** writes the node, with everything under it, as JSON.

## Test cases tab

The **Test cases** tab shows one row per case of the function chosen with **Edit tests**: its parameters, the initial
value of each global the function accesses, the expected return value and the expected final globals. Columns and
types come from the analysis file given on the Tree tab; without one, only the values the cases already hold have
columns. Some values cannot be changed here (hover for the reason): a member or element, a structured return or a
global the harness cannot use. A float result can be edited only where the case already has a tolerance for it, and no
case is added to a function with a struct or union parameter, or without an analysis file when it has no case yet.
**Reload** reads the file again. A blank cell means "not given". The **Notes** column names a parameter with no value.

**Add** and **Copy** create a case with an id the tool picks; a copy keeps the stubs, requirements and suites.
**Remove** and every edit reach the `.tests` file only on **Save**. Only edited cases change. A file changed by someone
else since it was loaded is not overwritten, and a file with comments is written only after you agree to lose them.
Opening another function or closing the window with unsaved edits asks first. A unit with no `.tests` file gets
`tests/<unit key>.tests` on the first save. The tab does nothing the commands
[`test-case-form`](commands.md#test-case-form), [`test-case-show`](commands.md#test-case-show) and
[`test-case-save`](commands.md#test-case-save) cannot do. Static functions, type checks, stubs and ranges are not
offered yet.

## Results tab

The **Results** tab lists every test of the tree last loaded, one row per failure: assertion, expected value, actual
value and location. Selecting a row opens that file with the line highlighted (read-only): the source the test named, or
for a generated case its entry in the `.tests` file. An error or timeout has no assertion and opens the test's own file.
When the named file cannot be found the window says so. Blanks inside values show as `_`. **Failures, errors and
timeouts only** hides the rest.

## Coverage tab

The **Coverage** tab takes its environments and units from the tree last loaded on the Tree tab. Choose an
environment and a unit, and the window asks the engine (`coverage-annotate`) for each line's status: `covered`,
`partial` (part of the line did not run), `uncovered`, or `justified`. The summary counts a line as covered when it
ran, the same figure the tree shows. The window reads no coverage files itself.

`justified` is shown when the engine reports it, but the engine reports none yet: recording justifications is
WP-COV-09. A unit whose coverage was measured before its source changed shows no lines at all, with the reason.

**Open HTML report…** opens a report you have already made (for example with `coverage-run --html`) in the system
browser. A file that is not there is reported, not opened; the window does not generate reports itself.

## Console tab

The **Console** tab lists every engine command the window runs, in order: each action on every tab, including
the ones that only read (a tree node opened, a scope previewed). Each command is one line you can paste into a
terminal to do the same thing. Before it, a `cd` (or `pushd` on Windows) line moves to the directory it ran in,
when that changed, because a relative path in a command resolves against it. After it, a numbered comment gives the
outcome: `# [N] exit code N`, `cancelled`, `crashed`, `failed to start` or `raised an error`. The number ties each
outcome to its command when two runs overlap.

Copying the whole tab into PowerShell or bash runs the commands and ignores the outcome comments. `cmd.exe` has no
`#` comments, so it reports each outcome line as not recognised; paste the commands only.

The line names the interpreter and module the window runs (`python -m ectt.cli ...`), because the project installs
no separate `ectt` command. POSIX lines use shell quoting. On Windows a word is quoted only when it contains a
character that `cmd.exe` or PowerShell would read as syntax, so `&`, `|`, `<`, `>` and `^` stay literal inside the
quotes. Three values do not paste exactly: one containing `"` (`cmd.exe` has no escape for it), one containing `%`
(`cmd.exe` expands it) and one containing `$` (PowerShell expands it). If the interpreter path contains a space,
PowerShell needs `&` in front of the line. The history is kept for the session only, and the tab keeps the most
recent 5000 commands.

## Build tab

The **Build** tab runs `build-run`: fill in the project root, the unit, the harness folder and an output folder outside
the source (optionally extra sources, a test-cases file, compiler flags and a time limit) and press **Build and run**.
While it runs a busy bar shows that work is in progress with the seconds elapsed; the engine reports no intermediate
stages, so there is no percentage. **Cancel** stops the run, including the compiler and any test it started; closing the window does the same. When the build fails, the table lists each compiler or linker
diagnostic with its severity, location and message; selecting one opens the source file inside the window with the line
highlighted (read-only). Lines the parser does not recognise stay visible in the compiler output below. A file outside
the root is opened when the compiler named it by an absolute path, such as a system header.

## Colours and spacing

The window follows the Windows light or dark setting and changes when the setting changes; there is nothing to
configure. All colours come from one palette per scheme (`src/ectt/gui/theme.py`); text on its background meets a
contrast of at least 7:1 (WCAG 2.1 AAA) for both schemes, and a test checks every pair. Pass, fail, error and timeout
counts and the stale mark are coloured, and are also written as text, so colour is never the only signal. The Tree
tab's Name column widens when you open a node, so no name is cut off. Spacing uses a 4, 8, 12 and 16 pixel scale.

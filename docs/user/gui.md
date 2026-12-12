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
  closing the window. The window runs no coverage, so the coverage column shows data only for gcov documents you have
  put in the results folder.
- **Open file** shows the node's source or `.tests` file, read only; there is no test editor yet.
- **Save report** writes the node, with everything under it, as JSON.

## Results tab

The **Results** tab lists every test of the tree last loaded, one row per failure: assertion, expected value, actual
value and location. Selecting a row opens that file with the line highlighted (read-only): the source the test named, or
for a generated case its entry in the `.tests` file. An error or timeout has no assertion and opens the test's own file.
When the named file cannot be found the window says so. Blanks inside values show as `_`. **Failures, errors and
timeouts only** hides the rest.

## Build tab

The **Build** tab runs `build-run`: fill in the project root, the unit, the harness folder and an output folder outside
the source (optionally extra sources, a test-cases file, compiler flags and a time limit) and press **Build and run**.
While it runs a busy bar shows that work is in progress with the seconds elapsed; the engine reports no intermediate
stages, so there is no percentage. **Cancel** stops the run, including the compiler and any test it started; closing the window does the same. When the build fails, the table lists each compiler or linker
diagnostic with its severity, location and message; selecting one opens the source file inside the window with the line
highlighted (read-only). Lines the parser does not recognise stay visible in the compiler output below. A file outside
the root is opened when the compiler named it by an absolute path, such as a system header.

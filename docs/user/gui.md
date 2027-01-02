# Desktop application

Install the optional extra and open the window:

```
pip install "ectt[gui]"
python -m ectt.gui
```

Apart from expanding ranges (Test cases tab), everything the window does, it does by running the same commands as the
command line, so nothing else can be done here that a terminal cannot do. The Console tab shows each command.

## Test a function in four steps

The window opens on one page. The line at the top says what to do next.

1. **Open code.** Press **Open a folder of C code** and choose the folder. No other file is needed: each `.c` file is read,
   with the folders that hold headers as include folders.
2. **Choose a function.** The list shows each function with the C keywords it uses. Click a keyword, such as `switch`, to
   see only the functions that use it.
3. **Fill in the test.** *Give it* holds the values the function is called with, *Answers from other files* what the
   functions it calls should answer, and *Expect back* what should be true afterwards. An empty box under *Expect back* is
   not checked. Then press **Save and run** (`F5`).
4. **See the result.** A value that differs is marked where you typed it, with what came back. *Ways through this
   function* lists each `if`, `case` and loop, and whether your tests have taken it. **Add a test for it** starts the next.

A `static` function can be called only from its own file, so the page offers a function that calls it. Code you edit in
another program is read again before the next run.

Everything below is for the **All tools** button, which shows the tabs, the panels and the toolbar. The choice is
remembered. Both ways use the same project and the same test files.

## The window

- **Project tree** at the left: the open project with each node's state, the search, and **Run tests**.
- **Work area** in the middle: Start, Run, Project, Scope, Build, Test cases, Coverage and Operations.
- **Output** below: Results and Console.
- **Toolbar** at the top: Run, Cancel, Build, Coverage, Generate report, Theme and Reduce motion.
- **Status bar** at the bottom: the run state in words, the last message (hover for the earlier ones), the progress of a
  run, and the environment.

The Project tree and Output panels can be moved, resized and closed; the **View** menu brings them back, and **Reset
layout** restores the first arrangement. The layout, the theme and the motion choice are your own settings. They are kept
in your user settings file, never in the project. The window needs at least 1024 x 640 pixels.

### Keyboard

| Keys | Action |
| --- | --- |
| `F5` / `Shift+F5` | Run the selected tests (all when nothing is selected) / cancel |
| `F7` | Build with the values on the Build tab |
| `F9` | Generate report for the unit chosen on the Coverage tab |
| `F8` / `Shift+F8` | Next / previous problem: failed tests first, then the last build's diagnostics |
| `Ctrl+1`, `Ctrl+2`, `Ctrl+3` | Go to the tree, the work area, the output |
| `Ctrl+F` | Search the tree |
| `Alt+Home` | Start page |
| `Ctrl+O` | Open a project |
| `F1` | This list, in the window |

The path from scope to report needs no mouse: `Ctrl+2` and the arrow keys pick the Scope tab, `Tab` and `Space` choose
the analysis, tick units and save; `F5` runs and `F9` makes the report. `Tab` walks every panel in reading order.

### Messages

A message appears at the bottom right when a run or a build ends, when something cannot be run, and when test cases are
saved. A success goes away by itself, but not while the pointer or the keyboard focus is on it. A failure stays until you
dismiss it (`Esc` when it has the focus) or start another run. **Show failures** opens the first failed test, **Show first
error** the first compiler error, and **Show run output** the output of a unit that could not be built.

## Start page

Six steps from source to report: Project, Scope, Build, Run, Coverage and Report. Each card says whether the step is
done, needs attention, is ready, or waits on an earlier one, and its button opens the right place. The outlined card is
the next thing to do. The page only reads what the other panels hold. The Report step opens an HTML report you have
already made; the window does not make one.

## Run view

The **Run** tab opens when a run starts. It shows the pass rate, how many tests passed, failed, had errors, timed out or
have not run, the time so far, the test now running, and a live feed of the last 200 finished tests, newest first. Choose
a test in the feed, once the run has ended, to see its result. The pass rate counts only tests that ran, and it is rounded down, so 100% means
that every one of them passed. When a unit could not be built, its tests count as not passed. Before the first run it shows the results stored in the project. A unit that could not be
built has no test results; the message at the end names it.

## Project tab

The **Project** tab creates or opens a project (a folder with the project file; your source is referenced in place and never
changed) and manages its environments. An environment is a named build set-up: source files (one per line) or a test
scope, the compiler (`gcc`, `clang`, `msvc`), the target (`host`, `embedded`), the coverage kind (`none`, `line`,
`branch`, `mcdc`) and the test framework (`unity`, `cmocka`). Each button runs the matching command (`project-create`,
`project-show`, `environment-create`, `environment-update`, `environment-delete`, `environment-list`), so a refusal shows
the same reason a terminal prints. Tick several environments and press **Check selection** to have the engine confirm
that all of them are usable; one that is not refuses the whole selection and names every problem. Running across the
ticked subset arrives with the execution package (WP-GUI-06). Opening a project loads its tree.

## Scope tab

The **Scope** tab turns several source files into one test scope and shows the consequence before anything is built.
Choose an analysis file (written by `analyze`), tick two or more of its units, and the preview lists what those units
would link from each other, which calls need a stub and who makes them, calls into system headers (never stubbed),
the number of indirect calls through function pointers, and symbol conflicts such as the same function defined in two
units. The preview is recomputed with every tick. **Save scope** writes
`scopes/<name>.scope` in the open project (`scope-create`); the unit names must be project-relative and inside the
project's source roots. Environments name a scope in the Project tab.

When the loaded analysis has files that did not parse and a project is open, the tab also lists the function names a
text scan finds in them. Choosing one shows the file at that line. This is only for finding your way: the names are not
in the analysis, cannot be put in a scope and are never used to generate tests.

## Project tree

The **Project tree** shows the open project as project, environment, unit, function and test case (`project-tree`). It
loads when a project opens; press **Load tree** to read it again. On its **Run settings** tab, give an analysis file to add the functions that have no tests yet, to mark sources changed since the
analysis, and so that a harness can be generated. Each row shows its pass, fail, error, timeout and not-run counts,
line coverage and a **stale** mark. A narrow panel shows only the name and the **State**: the outcome of a case, or the
number of tests passed out of all; make the panel wider to see every column. [`project-tree`](commands.md#project-tree) states how each figure is worked out.

**Search by name**, **status** and **Coverage below %** filter the tree and keep the parents of every match.

- **Run tests** runs the selected nodes (Ctrl+click or Shift+click for several): every test of the units under a
  project, environment or unit, and only its own tests for a function or a case, each once. Only highlighted rows run: a row that a search or filter hides is no longer selected. A bar shows the tests done
  out of the total, and the line under it the test now running or that a build is in progress. It runs `generate-harness` and then `build-run`, one unit at a time, and reloads the
  tree. Only environments with a host target and the `gcc` toolchain can be run. When a unit calls functions that
  are not in it and its stubs were never made, the window lists them and asks whether to generate them
  (`generate-harness --stubs auto`, which needs the analysis file); later runs reuse them. A `stubs.c` you wrote
  yourself is never replaced. A unit with no header of its own whose own functions and stubs share a struct by value
  does not build, and the window says so: add the header, or write `stubs.c` by hand. When generating
  again is refused, the harness that is there is built, and the console says so. A unit whose cases are
  spread over several `.tests` files, or share a file with another unit, is not run. A unit with no tests that cannot be
  built does not count against a run; the run output names it. A run of whole units is not called a success while a `.tests` file
  of the project cannot be read, because its tests are missing from the run. **Cancel** stops the run, as does
  closing the window. Coverage is measured when the environment asks for it. When its **sanitizers** box is ticked
  (host `gcc` only), the run is built with the address and undefined-behaviour sanitizers and a report fails the
  test; the compiler needs the sanitizer libraries, which MinGW on Windows does not have.
- **Open file** shows the node's source or `.tests` file, read only, on the **Details** tab under the tree. **Run
  output** beside it holds what the commands printed.
- **Edit tests** opens the cases of a function, or of a generated case, on the Test cases tab.
- **Debug test** builds the selected test and opens gdb, or lldb, on it in a console of its own, stopped at entry to
  the function the case tests. A hand-written test names no function, so it stops at the start of the test. Type
  `continue` to go on and `quit` to leave. The command and a VS Code `launch.json` come from `debug-prepare`; the
  Run output tab says where the file is. The debugger is listed on the Console tab. It needs gdb or lldb on PATH.
- **Save report** writes the node, with everything under it, as JSON.

## Errors and console lines

An error from the engine is shown as three lines: what happened, why (the engine's message and reason code), and one
next step. A console or output line that names a file and a line (`file:line:col`) is underlined: double-click it, or
put the cursor on it and press Enter, to open the source there.

## Test cases tab

The **Test cases** tab shows one row per case of the function chosen with **Edit tests**: its parameters, the initial
value of each global the function accesses, the expected return value, the expected final globals and what the function
must have written through its parameters (`<name> out`). Columns and types come from the analysis file given in the tree's **Run settings**; without one, only the values the cases already hold have
columns. Some values cannot be changed here (hover for the reason): a structured return or a
global the harness cannot use. A float result or output can be edited only where the case already has a tolerance for it, and no
case is added to a function with a parameter the editor cannot give, or without an analysis file when it has no case yet.

A struct, union or array has one column; choosing its cell opens its members and elements in a tree under the table,
to any depth. Enumerations are chosen by name, and a number outside its type, or text that is no number where one is
needed, is refused with the reason; a name or C expression is accepted and judged by the compiler. Giving a value to
one member of a union drops the others. In the tree, Enter or F2 edits the value and the arrow keys open and close
nodes. An array, struct or union parameter with no member given can instead be typed in its cell as one C expression,
such as the name of a global. Unnamed members and a structured return are not offered. A pointer member of a parameter
is typed as a C expression; a pointer or `long double` member of a global or an output cannot be set or checked. The
first 1024 elements of an array are shown.

A pointer parameter (or `a[]`) takes a number of elements or a C expression. Choose its cell and set **Elements**, or
type the number in brackets in the cell, such as `[8]`: the tool makes that many elements, 1 to 1024, and passes their
address. The tree then shows `[0]` to `[7]`; an element left blank is zero. With 0 elements the cell is typed as a C
expression, such as `NULL` or the address of a global. A smaller number drops the values beyond it, and an expression or a
blank drops them all, expected outputs included; they come back if the number grows again before you save. A pointer to `void`, a function, another pointer or a type the analysis
does not know takes only an expression.

**Output parameters**: the `<name> out` column holds what each element must be after the call; blank ones are not
checked. It is there for a pointer parameter the function can write through and for an array parameter, not for a pointer
to `const`. A pointer needs its number of elements first, and nothing can be expected of a parameter given as a C
expression.

**Reload** reads the file again. A blank cell means "not given". The **Notes** column names a parameter with no value.

**Add** and **Copy** create a case with an id the tool picks; a copy keeps the stubs, requirements and suites.
**Remove** and every edit reach the `.tests` file only on **Save**. Only edited cases change. A file changed by someone
else since it was loaded is not overwritten, and a file with comments is written only after you agree to lose them.
Opening another function or closing the window with unsaved edits asks first. A unit with no `.tests` file gets
`tests/<unit key>.tests` on the first save. The tab does nothing the commands
[`test-case-form`](commands.md#test-case-form), [`test-case-show`](commands.md#test-case-show) and
[`test-case-save`](commands.md#test-case-save) cannot do, except **Ranges**, which only the window offers. It makes several cases from the current one. Give a lowest and highest value (and a step) for one or more
integer inputs; every combination becomes a case, as ranged inputs do in the engine, and each expects what the base
case expects. **Boundary values only** gives lowest, lowest + 1, the middle, highest - 1 and highest instead, one input
at a time or in every combination, optionally with the values just outside the range marked as robustness cases; their
expected results are left blank. A case saved without expected results does not check them (expected stub calls, argument values and call order are
still checked), so give them before you save; a float global or output saved blank also loses its tolerance, which only the `.tests` file can give back. The dialog says how many cases will be created before it creates them, and refuses more
than 1000. Nothing reaches the file until **Save**. Members of structured inputs and float inputs take no range.

Static functions are not offered yet.

**Stubs** shows every external dependency of the environment's units and what the current case says about each. For a
dependency of the case's own unit you can set the behaviour (the default, one return value, or a sequence of them,
one per line), the number of calls expected (blank: not checked; 0: never called), the value written to each
non-const pointer parameter to a scalar, and the value expected of each integer, `_Bool` or enum parameter, one line
per call (line 2 is the second call; a blank line is not checked). **Not set** removes the case's setting. A function
that returns a struct or union is offered no return value.

**Call order**, below, belongs to the case: list every stub call the case makes, one dependency per line. The run
fails when the calls differ in any way, also by a call you did not list; leave it blank to check no order. Only
dependencies of the case's own unit are accepted; calls to one that cannot be programmed are not recorded and are
not part of the order.

OK holds it all in the editor and **Save** writes it. Dependencies of other units are listed for you to set from their
own cases, and a setting for a function that is no longer a dependency can only be removed. The view cannot turn
stubbing of a function off (the real function is not linked). A callback set in the file by hand is shown and kept. Run
with **Run**; a unit whose stubs were never generated asks first, as described under the tree. What a failed check
reports is described under [`generate-harness`](commands.md#generate-harness).

## C source tab

The **C source** tab edits test code written by hand: line numbers, C colouring, **New**, **Open**, **Save** (Ctrl+S)
and **Save as**. On the tree, **Edit tests** on a hand-written test that has run opens its harness at the test. Write
there only between the user-region comments, or the harness cannot be generated again. Tab types a tab; Escape leaves
the editor.

A saved file keeps its encoding (UTF-8, with or without a signature, or Latin-1) and its line ending. A file that
changed on disk since it was opened, or a file about to be replaced, is written only after you agree. A unit of the
loaded tree, a file that mixes line endings and a file the editor cannot write back unchanged are shown read only.
A `.c` file of your own, separate from the harness, can be edited here but is not built or run by the window or by
`build-run`.

## Results tab

The **Results** tab lists every test of the tree last loaded, one row per failure: assertion, expected value, actual
value and location. Selecting a row opens that file beside the list with the line highlighted (read-only), under a strip
with the place, the expected value and the actual value: the source the test named, or
for a generated case its entry in the `.tests` file. An error or timeout has no assertion and opens the test's own file.
When the named file cannot be found the window says so. Blanks inside values show as `_`. **Failures, errors and
timeouts only** hides the rest.

## Coverage tab

The **Coverage** tab takes its environments and units from the tree last loaded. Choose an
environment and a unit, and the window asks the engine (`coverage-annotate`) for each line's status: `covered`,
`partial` (part of the line did not run), `uncovered`, or `justified`. The summary counts a line as covered when it
ran, the same figure the tree shows. The window reads no coverage files itself. Beside the lines, one bar per unit shows its
line coverage; choose a bar to see that unit. A bar below 80% also carries the word **low**; this is only a hint, not a
threshold of your project.

A unit whose coverage was measured before its source changed shows no lines at all, with the reason.

**Justify…** records why the selected `uncovered` line cannot be covered by test. It asks for the author, the date
(today, editable) and the rationale, and runs `justification-add`; if the engine refuses, its reason is shown and what
you typed is kept. Line breaks in the rationale are stored as spaces. The line then reads `justified`, and the summary says how many lines are justified and that they
are not counted as covered. After the source, a file it includes, a compiler flag or the way it is compiled changes, the
justification stops applying, the summary says so, and the line reads `uncovered` again once measured. The summary also says when a
justification is not counted because what was compiled cannot be told (see `justification-add`). In **Condition detail...**, the same button records it for the selected condition with an
outcome not shown (GCC 14 or later, with an analysis of the current source), which is then marked `[justified]`.
**Condition detail...** and the report of **Generate report** judge only the newest coverage document, so after runs of
different builds they can count a justification that the Coverage tab and the **Reports** tab, which merge the runs,
report as not counted.
The window does not edit or remove a justification: delete its entry in `coverage/justifications.yaml` (see
`justification-add` in [commands](commands.md)).

**Open HTML report…** opens a report you have already made (for example with `coverage-run --html`) in the system
browser. A file that is not there is reported, not opened.

**Generate report** (toolbar, File menu and this tab) runs `coverage-run --html` on the coverage that the last run of
the chosen unit published, writes `<environment>/reports/<unit>.html` under the output folder and opens it. When it is
off, the tab and its tool tip say why: no unit, no coverage, a later run that published none, a source changed since
the measurement, or a command still running. **Cancel** stops it. An analysis path typed or pasted into the run
settings is taken when you run or generate; **Load tree** is not needed.

**Condition detail...** lists, for each partly covered decision of the unit, every condition with whether it has been
shown to decide the outcome when true and when false (masking MC/DC, GCC 14 or later). The figures are those of the
last run that published coverage, as in the generated report, so they can be lower than the merged line figures beside
them. **NOT shown** does not mean the condition never had that value: it may have been masked. Independence pairs are
not listed, because GCC records no test vectors. Without an analysis file on the Tree tab the decisions have no names
and the missing outcome reads **unknown**. Decisions the compiler recorded nothing for are listed with the reason.

## Reports tab

The **Reports** tab makes a report of the latest results with `report-generate` and shows it in the window. Choose the
kind (HTML, PDF, text, JUnit XML, LCOV or Cobertura XML), the environment and either one unit or all of them, then
**Make report**. Nothing is built or run. A partial report is marked as such beneath it, with the reason. The HTML
kind marks justified lines and lists their records.

**Recent reports** lists the files in the chosen environment's `reports` folder, newest first, including those made by
**Generate report**. Choose one to read it again. **Open outside** opens the shown file in the system's program for
it. The HTML view inside the window is simpler than a browser's: the report's own styling is not applied, apart from
the colours of the source lines, and nothing the report links to is loaded. Certification, summary, trend and archive
reports are not offered here.

## Traceability tab

The **Traceability** tab shows what `trace-matrix` answers for the project tree last loaded: each requirement with its
verdict, the test cases linked to it, and each case's outcome in every environment. It is read when you open the tab,
and again after the tree is reloaded. Name a requirements file (ReqIF, CSV or `ID: title` text; a relative path is
from the project folder) and press **Refresh** to see requirement titles, requirements with no test and links to
requirements the file does not have. Tests with no requirement are listed at the end.

Choose a test or one of its results to see the case where it is defined, with the failure or the reason it is out of
date above it. **Show source** opens the unit at the function under test (the line needs an analysis file on the Tree
tab), and **Show in Results** goes to the result. The filter box keeps the requirements whose id, title, tests or units
contain the text. To link a case to a requirement, add it to the case's `requirements` in the `.tests` file. While a
`.tests` file cannot be read, no matrix is shown and the message names the file.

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

## Colours, type and motion

The window follows the system's light or dark setting and changes when the setting changes. **View > Theme** chooses one of
them instead. All colours come from one palette per scheme (`src/ectt/gui/theme.py`); text on its background meets a
contrast of at least 7:1 (WCAG 2.1 AAA) for both schemes, and a test checks every pair. Outcomes, coverage and states are
coloured, and are also written as text, so colour is never the only signal. The tree's Name column widens when you open a
node, so no name is cut off. Text is set in Inter, and code, paths and figures in JetBrains Mono; both come with the
window (SIL Open Font License 1.1, see `LICENSES/`). C and YAML files are coloured with Pygments.

**Reduce motion** shows every change at once, without movement. It is also on when the system's own animation setting is
off (Windows "Animation effects", GNOME "Animations") or `ECTT_REDUCE_MOTION=1` is set.

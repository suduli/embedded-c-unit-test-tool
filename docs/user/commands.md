<!--
SPDX-License-Identifier: Apache-2.0
-->

# DRAFT: Command reference

> **Status: DRAFT** - authored for WP-CORE-07. This page describes only what
> exists in the code today; anything planned is marked **not yet available**.
> The final wording is the owner's decision.

Run a command as `python -m ectt.cli <command> <options>`. A shorter `ectt`
program is **not yet available**: the package installs no console script.

- `python -m ectt.cli --help` lists the commands.
- `python -m ectt.cli --list-commands` prints their names only.
- `python -m ectt.cli <command> --help` lists one command's options.

Every command also accepts `--target-id` (the session id of the operation it
addresses); only `operation.cancel` has a use for it.

Where an option says JSON, pass the JSON text itself as the argument. Where it
says path, pass a file path. Results are printed as JSON.

## Licence of generated files

The parts of generated files that come from ECTT are licensed under
[MIT-0](../../LICENSES/MIT-0.txt). ECTT claims no rights over your code or your test data.

## Exit codes

| code | meaning |
|---|---|
| 0 | success |
| 1 | tool error: bad input, refused operation, or no executor |
| 2 | command-line usage error |
| 10 | tests ran and at least one failed |
| 11 | coverage threshold not met |

## Logging and the diagnostic bundle

Two options go **before** the command name and apply to every command:

| option | value |
|---|---|
| `--verbosity` | `quiet`, `normal` (default), `verbose` or `debug`. The tool logs when a command starts, its options, how it ended and why it failed. The log is printed to standard error only at `verbose` and `debug`; `debug` adds option values. `quiet` records nothing. |
| `--diagnostic-bundle PATH` | write a JSON bundle to `PATH` when the command ends, **whether or not it failed**: the tool version, the options you gave (values cut at 200 characters; inline JSON only as its size), the log, the command, its exit status and the list of what a bundle contains. It holds no source code. A bundle that cannot be written is reported and makes a successful command exit 1. |

Example: `python -m ectt.cli --diagnostic-bundle bundle.json generate-harness ...`. Without
`--diagnostic-bundle` no bundle is written, even after a failure. The log covers commands, not the
inner steps of the tool.

## `generate-harness`

Write a unit's harness and external stubs into an output root.

| option | required | value |
|---|---|---|
| `--analysis` | yes | path to the analysis model JSON |
| `--unit` | yes | the unit's path as the analysis model records it |
| `--output` | yes | output root directory (confined, marked, regenerable) |
| `--stubs` | no | JSON list of `{"name", "return_type", "parameters": [[type, name], ...]}` for external direct callees, or `auto` to take them from the analysis file |
| `--headers` | no | JSON list of user headers that declare the stubbed types |
| `--test-cases` | no | a `.tests` file whose cases are written into the harness |
| `--reuse-stubs` | no | without `--stubs`, use the stubs and headers this harness was last generated with (recorded in `generate.json` beside it) |
| `--expose-statics` | no | include the unit's `.c` file in the harness so tests can call its `static` functions and reach its file-static variables; the file records each static function in a `ectt:exposes-static` comment |

With `--expose-statics`, `build-run` sees that the harness already includes the unit and does not compile the
unit again; the unit's own definitions can then clash with names in the harness (`ectt_...`), and changing
the option on an existing harness is refused as an edit outside the user regions: use a new output folder.

With `--test-cases`, each case becomes generated C in `harness.c`. A case can
set:

- `inputs.parameters`: every parameter of the function, by name; a struct, union or array parameter may be given
  member by member instead (`fr.mode`, `fr.samples[2]`, `buf[0]`). The object is built with a C initialiser, so what
  is not given is zero. A pointer parameter is given as a C expression, or as a number of elements in brackets
  (`buf: "[8]"`) with the elements by path (see below);
- `inputs.globals`: values given to globals before the call;
- `expected.return`: the value the function must return;
- `expected.globals`: values globals must have after the call;
- `expected.out_parameters`: values the function must have written through its parameters, by path (`buf[1]`, `out[0]`);
- `expected.comparison`: `<target>: {absolute: "0.001"}`, where the target is
  `return` or a name in `expected.globals` or `expected.out_parameters`; required for every float/double
  expectation and allowed for nothing else;
- `stubs`: behaviour, `expect_calls` and `expect_args` for functions listed in `--stubs`;
- `expected.call_order`: every stub call the case makes, in order, as a list of names.

```yaml
expected:
  call_order: ["bus_lock", "bus_read", "bus_unlock"]
stubs:
  bus_read:
    mode: "default"
    expect_args: {"address": ["0x10", "", "0x12"]}
```

```yaml
inputs:
  globals: {"g_count": "255"}
expected:
  return: "0"
  globals: {"g_count": "0", "g_gain": "1.5"}
  comparison: {"g_gain": {"absolute": "0.001"}}
```

A pointer parameter (also one written `a[]`) can point to elements the harness makes, as for
`int fill(const Cfg *cfg, u8 *buf, int len, int *out)`:

```yaml
inputs:
  parameters: {"cfg": "[1]", "cfg[0].gain": "5", "buf": "[8]", "buf[0]": "1", "len": "8", "out": "[1]"}
expected:
  out_parameters: {"buf[1]": "5", "out[0]": "8"}
```

The number is 1 to 1024, and elements not given are zero. In `expected.out_parameters` a plain `out` means `out[0]`
when the pointer leads to a single value, not a struct or union. The elements of a sized array parameter (`int a[4]`)
need no number, and can be expected when the array is given element by element. Refused are:

- elements of a pointer without a number, because the function could write past a guessed size;
- an index at or beyond the number, in the inputs or the expected outputs;
- elements or expected outputs of a parameter given as a C expression;
- an expected output behind a pointer to `const`, which the function cannot write;
- both `out` and `out[0]`;
- a number for a `void *`, a function pointer, a pointer to a pointer or a pointer to an opaque type: give these as
  C expressions.

A return value or global can be any integer type, `_Bool`, an enum, `float` or
`double`, spelled directly or through a typedef (`uint8_t`, `int32_t`).
Integers are compared as numbers: the expected value is not converted to the
type, so `-1` does not match a `uint32_t` holding 4294967295, and `256` does not
match a `uint8_t` holding 0. An initial value that an integer global cannot hold
(`300` for a `uint8_t`) fails the case instead of running it with another value.
Failures are reported as `result`, `global.<name>`, `global_init.<name>` or `param.<path>` (an expected output).

Only the members and elements of a global that a case names are set or checked;
the others keep their value. A `const` member of a global stops the build with
the compiler's own message.

A global must be defined or declared in the unit's source file and not be
`static`; a `const` global can be expected but not set. Globals keep what a case
leaves in them, so give every global the function reads an initial value if you
call the cases yourself in one process (`build-run` starts a process per case).

When any case sets `stubs` or `expected.call_order`, `stubs.c` is the programmable form and
`ectt_stubs.h` is written beside it.

`expect_args` names parameters of the stubbed function; entry n of a list is call n of this case,
and `""` leaves that call unchecked. Only integers, `_Bool` and enums can be checked: a pointer,
struct, union, float or unrecorded type is refused. A floating literal as the expected value is refused
too, but a floating macro or cast (`HALF`, `(float)3/2`) is not seen as one and is truncated to an
integer, as one given for `expected.return` already is. A check on a call the case did not make fails
with `not-called`, whatever an earlier case passed; a check past the stub's 16-call journal fails
with `not-recorded`. A wrong value is reported as `<name>_call<n>_<parameter>`.

`call_order` is the exact sequence over all the stubs, so a call that is missing, added or moved
fails it, also a call to a stub the list does not name. It is reported as `stub_call_order`; the
actual value is the number of calls made, `other-order` when that number matches, or
`not-recorded` past 64 calls. A dependency whose stub cannot be programmed (variadic, or with a function
pointer or array parameter) records no call, so its calls are not part of the order. A case that gives it starts from reset stubs when an earlier test in
the same process left calls behind. An empty list in the file is refused, since it would check
nothing: leave the key out.

A newer tool is needed for both keys: an older one refuses the file, naming the unknown key. A
file that uses neither is read and written as before. The CSV interchange is not protected the same
way: an older version importing one drops `expect_args` and reports only a digest mismatch (a CSV
with the call order column it refuses).

Anything else is refused by name and nothing is written: globals that are
static, whole arrays, structs or unions, pointers (their members and elements
are given by path, `g_frame.len`, `g_buf[2]`; two members of one union are
refused), a composite return, return types
other than those above (`long double`, pointers, structs), a floating value
expected of an integer, other comparisons, and a `unit` other than `--unit`.

The output lists `stale_digests`: cases whose recorded `digest` is missing or
does not match their content. They still run.

## `build-run`

Build a generated harness together with its unit using the host `gcc`, and run
its tests.

Tests come from a `.tests` file (see `generate-harness --test-cases`), from
hand-written C, or both. A case's result carries the case's content digest. If
the file no longer matches the cases in the harness, nothing runs: generate the
harness again. Nothing runs either when the generated cases were edited by hand.

```
ectt build-run --root . --unit src/calc.c --harness ../ectt-gen/calc --output ../ectt-build
```

The report carries `diagnostics` (the compiler's own lines) and `structured_diagnostics`: one entry per
problem with `file`, `line`, `column` (0 when unknown), `severity` (`error`, `warning`, `note`) and `message`, parsed
from GCC and Clang lines and from the GNU linker's unresolved-symbol lines, so a front end can open the location.

Write each test as a `void ectt_test_<name>(void)` function (not `static`) in the
`test-cases` user region of `harness.c`, and report a failed check with
`ectt_fail(assertion, expected, actual, file, line)`:

```c
void ectt_test_adds(void)
{
    if (calc_add(2, 3) != 5) {
        ectt_fail("sum", "5", "other", __FILE__, __LINE__);
    }
}
```

The command compiles `harness.c`, `stubs.c` when present, the unit and
`--sources`, adding the project root to the include path. Each test runs in its
own process with the build directory as working directory, so globals start from
their initial values and a crash (`error`) or hang (`timeout`) costs only that
test. The report is printed and the result set is written to `results.json` in
the build directory, the file `archive-export --results` takes. A harness that
does not compile gives outcome `build_failed` with the compiler's messages.

Exit code 0 when every test passed, 10 when a test failed, crashed or timed out,
1 for a build failure, a harness with no tests or bad input.

The authored link plan is **not yet available** here: the link is the files named
on the command line. Cross compilers are also **not yet available**.

| option | required | value |
|---|---|---|
| `--root` | yes | project root directory |
| `--unit` | yes | the unit under test, relative to the root |
| `--harness` | yes | directory holding `harness.c` from `generate-harness` |
| `--output` | yes | build directory: outside the project, or below the project's output root (`build/ectt` by default) |
| `--sources` | no | JSON list of further C sources, relative to the root |
| `--test-cases` | no | the `.tests` file given to `generate-harness`; needed when the harness holds cases |
| `--cflags` | no | JSON list of extra compiler flags |
| `--sanitize` | no | `address`, `undefined` or `address,undefined`: build and link with those GCC sanitizers. A report fails the test (`sanitizer:<name>`). The toolchain needs the sanitizer libraries: MinGW on Windows has none, so the run ends `build_failed` |
| `--coverage` | no | collect host GCC/gcov line, branch and function coverage beside results; GCC 14+ also records MC/DC outcomes. Requires matching GCC/gcov versions on PATH. |
| `--timeout` | no | per-test timeout in seconds (default 30) |
| `--select` | no | JSON list of test names or case ids to run; all of them when omitted |
| `--progress` | no | report progress on standard error, one JSON line each: `{"ectt_progress": {"event": "build", "v": 1}}`, then `start` and `done` events with `index`, `total`, `test` and, when done, `outcome`. `v` is the version of this line format; it changes when a field is renamed, removed or changes meaning, not when one is added |

Beside `results.json` the command writes `inputs.json` (`schema_version` 1): the unit, the selected tests, the harness,
the case ids and hand-written tests it holds, the SHA-256 of the unit, further sources, stubs, project headers and the
files the compiler takes arguments from (`@file`, `-specs=`; not one only the compiler finds, nor one a specs file
takes in with `%include`), so that a change in any of them leaves the results out of date, `argument_files`, which of
those only give compiler arguments (coverage is left out when the content of one differs from what the measuring run
read, whatever its time says; a deleted one makes results out of date but not coverage), and
`status`: `done`, `build_failed` or `incomplete` (refused or stopped before it finished). `project-tree` needs it.
Its `compiled` holds what a justification binds to: the compiler flags (`--cflags` and the sanitizers, the project
folder written as `.`) and, for the unit and each further source, the project files it is compiled from and the files
the compiler takes arguments from (`@file`, nested ones too, and `-specs=`), with their SHA-256, line endings read as
LF (`null`: cannot be told). It also says whether the unit was compiled inside the harness (`--expose-statics`) and,
for a unit that uses `__has_include`, holds a digest of the lines its conditionals kept.

## `debug-prepare`

Build one test for a debugger and print the command that starts it. Nothing is run and no debugger is started.

| argument | required | meaning |
| --- | --- | --- |
| `--root` | yes | project root, as for `build-run` |
| `--unit` | yes | the unit under test |
| `--harness` | yes | the folder holding `harness.c` |
| `--output` | yes | build folder outside the project |
| `--test` | yes | the test or test case to debug |
| `--sources` | no | further sources to link, as for `build-run` |
| `--test-cases` | no | the `.tests` file given to `generate-harness`; needed when the harness holds cases |
| `--cflags` | no | JSON list of extra compiler flags |
| `--function` | no | function to stop in. Default: the case's function; a hand-written test names none, so it stops at the start of the test |
| `--debugger` | no | `gdb` or `lldb`, by name or path. Default: `gdb`, else `lldb`, from PATH |

The harness is built with `-g -O0`, without coverage or sanitizers. The output is JSON: `argv` (the command, as a
list of arguments), `cwd` to start it in, `program`, `test`, `breakpoint`, `stops_at` (`function` or `test`),
`debugger` and `launch_json`. A harness that does not build gives the output of `build-run` with
`outcome` `build_failed`.

What gdb is to do is in `ectt_debug.gdb` in the `--output` folder, and `argv` names it and the program relative to
`cwd`, so start the command there. No argument holds a space: the `gdb.exe` of some MinGW builds is a wrapper that
splits one at a space.

`.vscode/launch.json` in the `--output` folder holds the same launch for VS Code: open that folder, and use the
C/C++ extension for gdb or CodeLLDB for lldb. A file there that was edited by hand is left as it is, and
`launch_json_kept` says so. The project's own `.vscode` is never written.

On Windows, MinGW gcc and gdb cannot open a path with characters outside the system's code page.

## `project-tree`

Print the project as a tree of environments, units, functions and test cases, as JSON.

```
ectt project-tree --root . --status fail
```

It reads `environments/`, `scopes/`, `tests/**/*.tests` and, below the output root, `<environment>/results/`: every
`results.json` there and every `*.gcov.json` (or `.gcov.json.gz`) you have put there. It writes nothing.

| what | how it is worked out |
|---|---|
| counts | per environment: the newest run of all of a unit's tests, with newer `--select` runs over it. A run that did not build or finish leaves `not_run`, and so does a test without a result. A `results.json` without `inputs.json` is ignored |
| stale | the case was edited without its digest being updated; a result is for an older case or harness, or from a source, header or stub file that has since changed (not counted as pass or fail); results exist for a case that is gone; or the source differs from the one analysed |
| coverage | lines covered over lines known, from the gcov documents; a higher node adds up its units. `null` means no data, which is not 0 %. A document older (by file time) than the unit, its headers or stubs is left out and the unit is marked stale, so measure again after a checkout. No `ectt` command writes these documents: copy them into `results/` yourself |

`problems` lists files that could not be read and cases that belong to no environment.

| option | required | value |
|---|---|---|
| `--root` | yes | project root directory |
| `--analysis` | no | analysis model; adds its functions and marks sources changed since analysis |
| `--node` | no | print only this node and what is under it, by its `id` |
| `--match` | no | keep nodes whose name contains this text, ignoring case, with their parents |
| `--status` | no | `pass`, `fail`, `error`, `timeout`, `not_run`, `stale` or `untested` |
| `--coverage-below` | no | keep nodes whose coverage is strictly below this percentage (0 to 100) |

A test case node has `source_file` and `source_line`: its entry in the `.tests` file or, hand-written, its definition
in the harness. A failed case lists its `failures`: `assertion`, `expected`, `actual`, `reported` (what the harness printed) and the
`file` and `line` to open. A generated case points at its own entry in the `.tests` file. When no file is found,
`file` is empty. Blanks inside expected and actual values are printed by the harness as `_`.

## `trace-matrix`

Print the traceability matrix of the project, as JSON: each requirement, the test cases linked to it, and how each
ended.

```
ectt trace-matrix --root . --requirements requirements.csv
```

A case is linked by the `requirements` list in its `tests/*.tests` entry; there is no command that edits it. Adding a
link by hand changes the case: its earlier results count as `not_run` until it is run again, and it stays marked as
edited since its digest was recorded. The results are the ones `project-tree` shows, so a result from before the case
or a source changed counts as `not_run`.

- A test is one case of one unit. Where several units use the same case id, its `test_id` is `<id>@<unit>`, the unit
  with each blank written as `%20` and each `%` as `%25`.
- A test's `status` is the worst outcome among the environments that ran it (`fail`, `error`, `timeout`, `pass`), or
  `not_run` when none did. `locations` gives each environment's own `outcome`, `stale`, `notes`, and the `file` and
  `line` of the test.
- A requirement's `verdict` is `failed` when a linked test that ran failed, errored or timed out, `pass` when those
  that ran passed, and `unverified` when none ran. A generated test whose expected values are not reviewed does not
  count. A verdict is never inferred from coverage.
- `unlinked_tests` are tests with no requirement, including C tests written by hand.
- `--requirements` names the requirements to report on. With it, `unlinked_requirements` are those no test names and
  `unknown_requirements` are those a test names that the file does not have. Without it neither can be known, and both
  are empty. Links written in a ReqIF file are not used.

A `.tests` file that cannot be read, or a case defined in two files, is an error and no matrix is given: a failing test
could be missing from it. No matrix is given either while a result could be missing from it: results that cannot be
read or have no `inputs.json`; an environment file that cannot be used or a scope that cannot be read; a folder under
`tests/` or an environment's results that cannot be listed, or that is a link leading elsewhere or to nothing; results recorded, or
test cases written, under another spelling of a source than the file's own. The message names what is wrong.

Coverage data that cannot be read does not stop the matrix, nor does a damaged `results.json` of a run that a newer
full run replaced. An older results folder whose `inputs.json` is missing or cannot be read does, since its unit cannot
be known. `problems` lists what else could not be read or linked, for example a requirement id with a blank in it.

| option | required | value |
|---|---|---|
| `--root` | yes | project root directory |
| `--requirements` | no | requirements as ReqIF (`.reqif`, `.xml`), CSV (`.csv`: `id`, optional `title`, `text`) or `ID: title` lines |
| `--analysis` | no | analysis model; gives each test's `function_line` |

## `coverage-annotate`

Print the per-line coverage status of one unit in one environment, as JSON. It reads the same gcov documents as
`project-tree`, so the two agree.

```
ectt coverage-annotate --root . --environment host --unit src/a.c
```

Each line of the unit is `covered` (executed), `partial` (executed, but a block of it was not) or `uncovered`.
A line that ran and decides something also has `branches`: how many ways it can go (`total`) and how many of them
were taken (`covered`), when the environment measures branches.
When a line was executed in several runs, the counts add up, and a block counts as unexecuted if any run left it
unexecuted. A line that did not run, and that a justification of what was compiled covers, is `justified` and carries
its `justification_id` (see `justification-add`); a line that ran is never shown as justified. `justifications` is
`recorded` when the unit has any, of lines or of conditions, and `not_recorded` otherwise. `invalidated` lists the ids
of those that no longer apply because the source, an included file, a build flag or the way it is compiled changed.
`unverifiable` lists those
not counted because what was compiled cannot be told, and `problems` says so; with no coverage document at all, neither
list names any. A justification changes no
coverage figure: `project-tree` and the thresholds count only what ran. A damaged `coverage/justifications.yaml` is an error.

When the unit has no coverage, `measured` is false and `reason` is `no_coverage_data`. When its source file is
missing, `reason` is `source_missing` and there are no lines. Coverage measured before the source changed is left
out, as the tree leaves it out: if no current coverage remains, `reason` is `stale` and there are no lines, because
old line numbers are not applied to changed code. If current coverage remains beside it, the lines are the current
ones and `stale` is `true`. Measure again after a checkout.

| option | required | value |
|---|---|---|
| `--root` | yes | project root directory |
| `--environment` | yes | the environment whose coverage is read |
| `--unit` | yes | the unit, as the tree names it (a source path) |

## `report-generate`

Write one report of the latest results of an environment, or of one of its units, and print where it is, as JSON.
It builds and runs nothing.

```
ectt report-generate --root . --environment host --kind html
ectt report-generate --root . --environment host --unit src/a.c --kind junit
```

| kind | file name ends | content |
|---|---|---|
| `html` | `.html` | tests, coverage and annotated source |
| `pdf` | `.pdf` | tests and coverage, paginated |
| `text` | `.txt` | tests and coverage |
| `junit` | `.junit.xml` | test results |
| `lcov` | `.info` | line and function coverage |
| `cobertura` | `.cobertura.xml` | line counts and rates of each unit; the per-line detail is in `lcov` |

The file is `<output folder>/<environment>/reports/environment<ending>`, or `<unit>-latest<ending>` for one unit, and
replaces the one made before. Results and coverage are read as `project-tree` reads them, so the two agree: a result
older than its case or its sources is `not_run`. A report is partial when a test has no current result, a unit has a
note, such as a failed build, a unit of the scope has no test or, where coverage is measured, no current coverage,
a file of the project or of its results cannot be read, or test cases are in no environment and could be of this
scope: the unit they name is no file (a typo, a rename), is a header, or is a unit of the report spelled another
way (cases of a source file that no environment has leave it complete); `partial` and `notes` in the output say so and why. A unit
without current coverage is not listed in the coverage figures at all, so those cover less than the scope. The HTML, PDF and text reports say `partial: yes`, without the notes. JUnit XML, LCOV and
Cobertura XML have no place for it, so there only the command's output and the window say it (in JUnit a test without
a current result is `skipped`). When the scope covers several units, a test is named `<unit>:<test>`. White space in a
name is written `%20`.

The HTML report shows justifications (see `justification-add`): a line a valid one covers reads `justified`, and each
record of a unit with measured coverage is listed with its state, judged against all the runs that coverage was merged
from, as `coverage-annotate` does. A justified condition is only listed, as this report has no MC/DC detail. No figure
changes, the other kinds do not show them, and a damaged `coverage/justifications.yaml` is an error.

`tests` in the output counts the outcomes. The HTML, PDF and text reports name the tool version, the compiler as the
run recorded it, the target and `executed_at`, which is when the newest run behind the report ended, or `unknown`
when no current result exists. JUnit XML, LCOV and Cobertura XML carry none of these. When the scope has no data for
the kind (no test for `junit`, no coverage for `lcov` and `cobertura`, neither for the others), nothing is written and
the command is refused.

| option | required | value |
|---|---|---|
| `--root` | yes | project directory |
| `--environment` | yes | the environment whose results are reported |
| `--kind` | yes | `html`, `pdf`, `text`, `junit`, `lcov` or `cobertura` |
| `--unit` | no | report only this unit, as the tree names it; without it, every unit |

## `justification-add`

Record why a line or a condition cannot be covered by test (coverage by analysis). It is written to
`coverage/justifications.yaml` in the project and printed as JSON.

```
ectt justification-add --root . --environment host --unit src/a.c --line 12 \
    --author "A. Reviewer" --date 2026-12-25 --rationale "Defensive: the caller never passes a negative length"
```

The construct must be uncovered in the unit's current coverage, merged over the environment's runs as `project-tree`
merges it. A line that ran (`covered` or `partial`), a line with no instrumented code, a unit with no coverage or with
coverage measured before the source changed, a construct already justified, and coverage whose build cannot be told
(see below) are refused.

One condition of a decision is justified by adding `--condition`, `--expression` and `--analysis`; `--line` is then the
decision's line, and all three are as `coverage-run` shows them in `measurement.decisions`. It needs GCC 14 or later
and an analysis of the source as it is now. A condition shown both ways, one that cannot be told apart from another
decision on the same line, and one whose missing outcome is not known (some ternaries) are refused.

```
ectt justification-add --root . --environment host --unit src/a.c --line 20 --condition 1 \
    --expression "a > 0 && b > 0" --analysis build/analysis/analysis.json \
    --author "A. Reviewer" --date 2026-12-25 --rationale "b is checked by the caller"
```

Each record holds its id, file, lines, author, date, rationale and `source_digest` (a condition also its index,
expression and function). The digest is of what the coverage was compiled from, as `build-run` recorded it: the unit,
the files below the project root that it includes, the compiler flags and the files they are read from (`@file`,
nested ones too, and `-specs=`, wherever they are), and whether the unit was compiled inside the harness
(`--expose-statics`). For a unit that uses `__has_include` it is also of the lines its conditionals kept, so a header
that is only asked for counts. A change to any of them stops the record applying: it is then reported as invalidated
and the construct reads as uncovered until you justify it again. Coverage whose files have changed since it was
measured cannot be justified, whatever their time stamps say. A file added since (a header earlier on the include
path, or one `__has_include` asks for) is seen when you measure again. A clean rebuild, another checkout folder or
other line endings change nothing.

A record does not count, and is reported as unverifiable, when that cannot be told: a gcov document without the
`inputs.json` of its run beside it (copied in by hand, or from an earlier version of the tool), a listed file that is
gone or cannot be read, or coverage merged from runs with different flags or files. Measure again with
`build-run --coverage`. A `-specs=` file that only the compiler finds, in its own folders, cannot be read, and one with
`%include` in it is treated the same: a record is not counted for such a build.

Not checked: other files outside the project root (compiler and vendor headers), objects and libraries that are
linked in, the compiler version, environment variables such as `CPATH`, and, with `--expose-statics`, the text of the
harness itself. A flag that names a folder outside the project differs between machines, so a record made with it
applies only where the flag reads the same; so does an argument file that spells out the project folder. With
`__has_include`, conditionals that follow the platform keep other lines on another platform, and the record lapses
there.

The store is an authored file to keep under version control; to withdraw a justification, delete its entry, and delete
the file with the last one (a `justifications:` key with nothing under it is refused). There is no command for that
yet. A record names no environment: it applies wherever the construct did not run and the same files and flags were
compiled. Where they differ it is listed as invalidated, and the construct can be justified again for that build. The
old record stays listed until you delete its entry.

`justified` is never counted as covered.

| option | required | value |
|---|---|---|
| `--root` | yes | project root directory |
| `--environment` | yes | the environment whose coverage shows the construct uncovered |
| `--unit` | yes | the unit, as the tree names it (a source path) |
| `--line` | yes | the line, or the line of the condition's decision |
| `--author` | yes | who justifies it |
| `--date` | yes | the date of the justification, `YYYY-MM-DD`; the engine does not read the clock |
| `--rationale` | yes | why it cannot be covered by test |
| `--condition` | no | the condition's index from 0 |
| `--expression` | no | the decision's expression (with `--condition`) |
| `--analysis` | no | the analysis model of this source (with `--condition`) |

## `host-run`

Run a recorded suite on the host, only if host and target plans match.

| option | required | value |
|---|---|---|
| `--profile` | yes | path to the stored host profile JSON |
| `--host-plan` | yes | JSON: `{case_digests, generated_code_digest, config}` |
| `--target-plan` | yes | the same shape, for the target |
| `--record` | yes | path to the stored suite record JSON |
| `--root` | yes | project root the record was written against |
| `--current` | yes | JSON object of test id to current content digest |
| `--run-label` | yes | single-token label naming this run |
| `--timeout` | no | per-test timeout in seconds (default 30) |
| `--argv-prefix` | no | JSON list put in front of the executable (interpreter stubs) |

## `coverage-run`

Plan and measure MC/DC-aware coverage for one unit. It does not build or run
anything; it reads a gcov document you captured.

When the project at `--root` has justifications for the unit and `--gcov` is given, the output adds
`justifications`, each with a `state` of
`valid`, `invalidated` or `unverifiable` (the `--gcov` document is not the one `build-run` published, or has no
`inputs.json` beside it; see `justification-add`), and the HTML report lists them with author, date and rationale, shows a justified line as
`justified` and marks a justified condition. The measurement and every coverage figure are the same with or without
them.

| option | required | value |
|---|---|---|
| `--config` | yes | built-in toolchain configuration name (`gcc`, `clang`) |
| `--source` | yes | the unit's path as the analysis model records it |
| `--gcov` | no | path to a captured gcov JSON document |
| `--analysis` | no | path to the analysis model JSON with the unit's decisions |
| `--root` | no | project root that a relative `--source` is under (default: the working directory) |
| `--version-text` | no | captured `<compiler> --version` output |
| `--probe-evidence` | no | path to a recorded condition-limit probe JSON |
| `--html` | no | write the HTML report with per-decision MC/DC detail here |

## `cbt-impact`

Map a source diff to the affected constructs.

| option | required | value |
|---|---|---|
| `--diff` | yes | JSON list of `{path, old_digest, new_digest, ranges}` |
| `--extents` | yes | JSON object of path to `{function: [first, last]}` |

## `cbt-subset-run`

Run selected tests of a recorded suite.

| option | required | value |
|---|---|---|
| `--record` | yes | path to the stored suite record JSON |
| `--root` | yes | project root the record was written against |
| `--current` | yes | JSON object of test id to current content digest |
| `--select` | yes | comma-separated test ids |
| `--run-label` | yes | single-token label naming this run |
| `--timeout` | no | per-test timeout in seconds (default 30) |
| `--argv-prefix` | no | JSON list put in front of the executable |

## `cbt-compare-runs`

Compare a run against a baseline.

| option | required | value |
|---|---|---|
| `--baseline` | yes | JSON object of test id to outcome |
| `--current` | yes | JSON object of test id to outcome |
| `--coverage-baseline` | no | JSON metric to `{covered, total}` for the baseline |
| `--coverage-current` | no | the same for the current run |

## `cbt-minimize-suite`

Compute the smallest suite that loses no coverage.

| option | required | value |
|---|---|---|
| `--coverage` | yes | JSON object of test id to list of constructs |

## `project-check`

Report stored references that no longer resolve (source roots and the output
root). Exit code 0 when nothing required is missing, 1 otherwise; the report is
printed either way. Checking requirement and configuration references is
**not yet available**.

| option | required | value |
|---|---|---|
| `--root` | yes | project root directory |

## `project-create`

Create a project in a directory: writes the project file (named ectt dot project), which references your source in place and never copies or
changes it. An existing project is refused.

| option | required | value |
|---|---|---|
| `--root` | yes | directory to create the project in |
| `--name` | no | project name (default: the directory name) |
| `--source-roots` | no | JSON list of project-relative source directories |
| `--output-root` | no | project-relative output directory |

## `project-show`

Print the manifest of the project at `--root`.

| option | required | value |
|---|---|---|
| `--root` | yes | project root directory |

## Environments

An environment is one file, `environments/<name>.env`, naming the source selection or test scope, the toolchain
(`gcc`, `clang`, `msvc`), the target (`host`, `embedded`), the coverage kind (`none`, `line`, `branch`, `mcdc`; the
highest kind collected) and the framework (`unity`, `cmocka`). Give either `--sources` or `--scope`. Only the shape is
checked when you write; whether a source file or scope exists is checked when the environment is built or run. A name
starts with a letter, digit or `_`, then letters, digits, `_`, `.` and `-` (at most 64, no trailing dot, no Windows device name), and two names that differ
only in case are refused.

## `environment-create`

Create an environment; one that exists is refused.

| option | required | value |
|---|---|---|
| `--root` | yes | project root directory |
| `--name` | yes | environment name (starts with a letter, digit or _; then letters, digits, _ . -; at most 64) |
| `--toolchain` | yes | gcc, clang or msvc |
| `--target` | yes | host or embedded |
| `--framework` | yes | unity or cmocka |
| `--coverage` | no | none, line, branch or mcdc (default none) |
| `--scope` | no | test scope name (instead of --sources) |
| `--sources` | no | JSON list of project-relative source files (instead of --scope) |
| `--sanitize` | no | build the run with the address and undefined sanitizers (host gcc only) |

## `environment-update`

Replace the definition of an existing environment (same options as `environment-create`); saving an unchanged
definition leaves the file as it was.

| option | required | value |
|---|---|---|
| `--root` | yes | project root directory |
| `--name` | yes | environment name (starts with a letter, digit or _; then letters, digits, _ . -; at most 64) |
| `--toolchain` | yes | gcc, clang or msvc |
| `--target` | yes | host or embedded |
| `--framework` | yes | unity or cmocka |
| `--coverage` | no | none, line, branch or mcdc (default none) |
| `--scope` | no | test scope name (instead of --sources) |
| `--sources` | no | JSON list of project-relative source files (instead of --scope) |
| `--sanitize` | no | build the run with the address and undefined sanitizers (host gcc only) |
| `--discard-comments` | no | overwrite a file that has YAML comments (the comments are lost) |

## `environment-delete`

Delete an environment file. Its build outputs are left where they are.

| option | required | value |
|---|---|---|
| `--root` | yes | project root directory |
| `--name` | yes | environment name (starts with a letter, digit or _; then letters, digits, _ . -; at most 64) |

## `environment-list`

List the environments of a project, sorted by name; an unreadable file is listed with its problem rather than hiding
the others. With `--names` the named environments are selected for a run: the whole selection is refused (exit 1,
every problem named) if any is missing or unusable, so a run over a subset never starts partially.

| option | required | value |
|---|---|---|
| `--root` | yes | project root directory |
| `--names` | no | JSON list of environment names to select; any unusable one refuses the whole selection |

## `function-list`

List every function of an analysis with the C keywords it uses, as JSON. Each function has its `signature`, whether it
is `static`, its `callers` in the same file, the functions it calls that are defined elsewhere (`calls_outside`), its
`keywords`, the keywords behind each parameter and the result (`words`: `uint8_t` is `unsigned char`), and its `paths`:
each `if`, `else`, `case`, `default`, `for`, `while` and `?:` with its line. `keywords` lists each keyword in use, what it
means for a test, and how many functions use it.

| option | required | value |
|---|---|---|
| `--analysis` | yes | analysis model JSON file |
| `--root` | yes | project root; the sources are read from it |

## `scope-preview`

Show, before anything is built, what a set of units would link and what it would need stubbed: calls to a function
another member defines (intra-scope, linked real), calls into system headers (library, never stubbed), indirect calls
through a function pointer (counted, the target is never guessed), and external calls (each is a stub candidate, with
the members that call it). Symbol conflicts between the members are listed: the same non-static function defined twice,
a file-static name that collides, or one name with mixed linkage. Units that are not in the analysis, or failed in it,
are listed as unanalysed. The output also lists every unit the analysis holds (`available`) and the ones that failed
(`failed`), so a front end can offer them. Members are read as project-relative POSIX paths (`src\a.c` and `./src/a.c` name `src/a.c`); a path that is not, or a unit listed twice, is refused. `too_small` is true below two members, the size `scope-create` needs. A member's own definition wins over a system-header declaration of the same name. A static function of another member does not satisfy a call. Run `analyze` first.

| option | required | value |
|---|---|---|
| `--analysis` | yes | analysis file written by analyze |
| `--members` | yes | JSON list of the units (as named in the analysis, or project-relative) forming the scope |

## `scope-create`

Save a scope of two or more distinct, project-relative source files, inside the declared source roots, as
`scopes/<name>.scope`; a name ending in `.scope` is refused. An existing scope, or one that differs only in case, is refused, as is a member list that differs only in case. A project with no declared source roots accepts any project-relative path. An environment names a scope
with `--scope`.

| option | required | value |
|---|---|---|
| `--root` | yes | project root directory |
| `--name` | yes | scope name (starts with a letter, digit or _; then letters, digits, _ . -; at most 64) |
| `--members` | yes | JSON list of the units (as named in the analysis, or project-relative) forming the scope |

## `scope-list`

List the scopes of a project, sorted by name; an unreadable file is listed with its problem.

| option | required | value |
|---|---|---|
| `--root` | yes | project root directory |

## `test-case-form`

Print what a case of one function can hold: its parameters in declaration order, the globals it accesses sorted by
name, its return type (`""` for `void`) and whether a returned value can be checked (`return_comparable`). Each parameter and global has a `shape`, the tree of its members and elements (`kind`, `type`, `members`,
`length`, `element`, enumeration `names`, integer `min` and `max`); `return_shape` is the same for the return. A
parameter whose shape cannot be given is not `usable`. A pointer parameter that can be given a number of elements has
the shape of one of them in `element` and its type in `element_ref`; `output`, in the parameter and in its shape, says
whether the function can write through it, so that `expected_out_parameters` can name it.
`return_needs_tolerance` and a global's `needs_tolerance` mark float results, which need a tolerance in the case. `stubs` lists the unit's external dependencies, the functions its harness stubs: `name`, `return` (the declared type, `""` for `void`), `return_why_not` (why no return value can be given, as for a struct, else `""`), `outs` (the parameters a stub can write through), `args` (the parameters whose value a case can check) and `why_not` (why a case cannot program it, else `""`). `input` and `expected` say whether the harness can set or check a global,
with `why_not` in words when it cannot: static, not defined in the unit, type not recorded or not a scalar (neither),
or `const` (no input). A type that cannot be spelled is `?`. An unknown or failed unit, an unknown function and a
static function are refused. Run `analyze` first.

| option | required | value |
|---|---|---|
| `--analysis` | yes | analysis file written by analyze |
| `--unit` | yes | the unit, as the analysis names it |
| `--function` | yes | the function under test |

## `test-case-show`

Print the cases of one `.tests` file, with the SHA-256 `digest` of the file and the number of `comments` in it. A file
that does not exist gives no cases and an empty digest. With `--unit`, `unit_files` lists the files holding cases of
that unit and `taken_ids` the ids it uses in files other than the one shown; `--file` may then be left out, and the
unit's first file (or `tests/<unit key>.tests`) is used. Each case names its stubbed dependencies in `stubs` and gives
their settings, as the file holds them, in `stub_specs`; `call_order` is the expected sequence of stub calls, `[]` when
not checked.

| option | required | value |
|---|---|---|
| `--root` | yes | project root directory |
| `--file` | no | a `tests/**/*.tests` file, relative to the project root; needed without `--unit` |
| `--unit` | no | a unit, as its cases name it |

## `test-case-save`

Add, change, copy or remove cases of one `.tests` file and print it as `test-case-show` does. Each edit names `id`,
`unit` and `function`; it may give `parameters`, `globals`, `return`, `expected_globals` and `expected_out_parameters` (path to value) (a text sets the value,
`null` removes it, a name left out stays), `tolerances` (expected value to how far off it may be, for `float` and `double`; `return` names the result), `robustness` (`true` marks a case that supplies invalid input) and, for a new case, `copy_of`. `stubs` maps a dependency to its whole setting, or `null` to remove it: `mode` (`default`, `fixed`, `sequence` or `callback`), `returns` (a list: one value for `fixed`, at least one for `sequence`, the function's name for `callback`), `expect_calls` (a non-negative integer as text), `expect_args` (parameter name to a list of values, one per call, `""` for a call not checked) and `out_parameters` (parameter name to value). `call_order` is a list of dependency names; `[]` or `null` removes it. A value that is not a plain C expression, an expected argument with a quote or backslash, a name that is not a C identifier, and any other key, are refused. Save does not read the analysis: a setting or call order for a function that is not a dependency of the unit, a return value for a `void` function, a number for a struct or union return, an argument that cannot be compared or an output parameter the stub does not have is saved, and `generate-harness` then refuses the whole unit, naming the case. Only edited cases change. The save is refused
when the file's digest differs from `--digest`, when a new id is already used for the unit in another file, and when
the file has comments and `--discard-comments` is not given. A case without a digest is written back without one, so it
stays stale. Removing an expected global or output also removes its tolerance; a removed `return` keeps its own. A value the file cannot keep as typed is refused, and so is a new case while another `.tests` file cannot be
read.

| option | required | value |
|---|---|---|
| `--root` | yes | project root directory |
| `--file` | yes | a `tests/**/*.tests` file, relative to the project root |
| `--edits` | yes | JSON list of edits |
| `--digest` | yes | the digest `test-case-show` gave, empty for a new file |
| `--remove` | no | JSON list of case ids to remove |
| `--discard-comments` | no | overwrite a file that has comments, which are lost |

## `archive-export`

Write a self-contained record of one verification run and print its id. The
project manifest is the configuration section; the other sections are included
when you pass them. One test-cases file per record; collecting a whole project's
cases is **not yet available**.

| option | required | value |
|---|---|---|
| `--root` | yes | project root directory |
| `--out` | yes | archive record file to write |
| `--results` | no | result set JSON file |
| `--test-cases` | no | test cases YAML file |
| `--coverage` | no | JSON file: list of `{unit, covered, total}` |

## `archive-verify`

Report whether this tool version can reproduce a record. Exit code 0 when the
verdict is `reproducible`, 1 otherwise (`corrupt_record` or
`tool_version_mismatch`); the verdict is printed either way.

| option | required | value |
|---|---|---|
| `--archive` | yes | archive record file to check |

## `version`

Print the tool version, build id, Python version and runtime dependency versions
as JSON. The build id is `unset` unless the build recorded `ECTT_BUILD_ID`.

## `analyze`

```
ectt analyze --compdb build/compile_commands.json --root . --output ../ectt-out
```

Analyse every `.c` entry of a compilation database and write `analysis.json`
into the output directory, which must be outside the project's source folders (`build/ectt` of a project is).

Without `--compdb`, every `.c` file under the root is analysed, and each folder that holds a header is an include
folder. Hidden folders and folders whose name starts with `build` are left out. `flags` in the output gives, for each
file, what to pass to `build-run --cflags` so that the same headers are found.

A file that cannot be analysed is recorded in the model as failed and the others
continue; the exit code is then 1. For each failed file the output also has
`navigation_only`: function names and line numbers found by scanning the text.
It helps you find your way; it is not parsed, not in the model and never used to
generate tests. Entries that are not `.c` files, and a second
entry for a file already analysed, are listed as skipped. The compiler named in
the database is never run. If your sources include headers such as `<stdint.h>`,
add `--system-headers-from gcc` (or your cross compiler): that compiler is run to
ask where its headers are.

Results are cached per file in `cache/` under the output directory, so a second run parses only the
files whose source, included headers or compiler flags changed, or all of them after an upgrade of the
tool or libclang. Delete the folder to parse everything again. A database with 8 or
more entries is parsed in several processes (at most 8); the result is the same.

| option | required | value |
|---|---|---|
| `--compdb` | no | `compile_commands.json` to read; every `.c` file under the root when left out |
| `--root` | yes | project root; every source must be inside it |
| `--output` | yes | directory outside the project for `analysis.json` |
| `--system-headers-from` | no | compiler to ask for its header folders (it is run) |

## `compiler-check`

Report whether `gcc` and `clang` are on the PATH and which version each states,
as JSON. Each is `found`, `missing` or `unreadable`. Nothing is built. The exit
code is 1 when neither is `found`.

## `environment-check`

Check what this machine provides and say what is missing, as JSON: `gcc`, `clang`, `gcov`,
`gdb`, a loadable `libclang`, and MC/DC support (GCC 14 or later). To run the tool you need one
host compiler that states its version and a loadable `libclang`; the exit code is 1 when either is
missing, and `missing_required` names it. `gcov`, `gdb` and MC/DC are reported only. It runs only when
you ask: the tool does not check on its own on first run yet.

## `operation.cancel`

Request cancellation of a running operation. Running it from the command line
is **not yet available**: it reports that this build has no executor.

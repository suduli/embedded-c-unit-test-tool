# One guided page, built on the C keywords

Issue [#576](https://github.com/suduli/embedded-c-unit-test-tool/issues/576). Requirements TOOL-UIX-030, 060, 110, 130, 150, 170, 220 and TOOL-ING-060.

## Why

A tester has C code and one question: does this function do what I expect? The window answered with nine tabs, two panels and five toolbar buttons, all at once and all equal. To reach a first result the tester had to make a compilation database, a project, an environment and an analysis, each on another tab, then guess that **Edit tests** in the tree opens a table on another tab. When a step was missing, the message named the missing thing ("This node has no tests to run") and not the next action.

## The flow

| Step | The user sees | The user does | Then |
| --- | --- | --- | --- |
| 1 Open code | One button, and the last folder | Chooses a folder of C code | The code is read. No other file is asked for |
| 2 Choose a function | The C keywords in the code, the functions, one suggestion | Clicks a keyword to narrow the list, clicks a function | Its form opens beside its source |
| 3 Fill in the test | **Give it**, **Answers from other files**, **Expect back** | Types values; the page says which is still missing | **Save and run** |
| 4 See the result | Passed, or what was expected and what came back, at the value itself | Corrects a value, or presses **Add a test for it** | Back to 3, until every way has run |

There is one main button, and one line that says what to do next.

## The C keywords are the base

One table (`ectt.ana.keywords`) gives every C99 keyword a group and a meaning for somebody who writes a test. Everything else follows from it:

- **Which way it goes** (`if`, `else`, `switch`, `case`, `default`, `for`, `while`, `do`, `goto`, ...): the list of ways through a function, and what a test needs to take each.
- **What values it uses** (`int`, `float`, `enum`, `struct`, ...): which box the form shows. An `enum` is a list of names, a `struct` one box for each member, a `float` has a tolerance. A type name is followed to its keyword, so `uint8_t` is `unsigned char`.
- **Who can see or change it** (`static`, `extern`, `const`, `volatile`, ...): what can be called, answered or expected. A `static` function cannot be called from a test, so the page leads to a function that calls it. An `extern` function gets a stand-in with an answer. A `const` pointee is not expected back.

Comments, strings and preprocessor lines are left out. `function-list` gives the same facts on the command line.

## Rules

- A folder without a compilation database is read as it is: each `.c` file, with every folder that holds a header as an include folder. Folders that start with `.` or `build` are left out. A `compile_commands.json` in the folder or in its `build` folder is used instead, with its flags.
- A wrong folder is not changed: a project is written only after code was read.
- A file that cannot be read does not stop the others. Its name and the compiler's reason are shown.
- A way counts as done only when its decision went both ways. One way is shown as "not every way yet".
- Source edited since it was read is read again before a run.
- Unsaved values are asked about before they would be lost.
- The stand-ins and the harness need the same types. When the unit has no header of its own, the harness includes the project header that defines a type instead of writing the type again. Before, both defined them and the build failed.

## All tools

The tabs, panels and toolbar are unchanged behind **All tools**, off at first and remembered. An existing test file opens in either.

## Left out

Editing the include folders on the page, choosing a compiler, MC/DC and reports stay under **All tools**.

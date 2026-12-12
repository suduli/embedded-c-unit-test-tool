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

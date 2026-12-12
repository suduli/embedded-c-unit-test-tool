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

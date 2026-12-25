# Verification Analysis Note — WP-GUI-01 (Desktop Shell: Workbench, Look, Motion and Feedback)

Analysis evidence for the parts of the desktop shell that `docs/plans/frontend-implementation-plan.md` covers.
Status: **implemented** (evidence-backed), with the limits listed below. Executor: Claude, 2026-12-23. Work item: #494.
This note does not close a work package.

## Acceptance criteria

The criteria are the plan's, by phase. Tests are in `tests/gui/` unless a path is given.

| phase | criterion | evidence |
|---|---|---|
| 0 | A dependency whose licence is not allowed fails the build (TOOL-LIC-060) | `tests/tools/test_licence_check.py`; `python tools/licence_check.py`; a step in `tests.yml` on Linux and Windows |
| 0 | No banned Qt module is imported (TOOL-LIC-020) | `tests/core/test_gui_banned_imports.py` |
| 1 | Every text pair of both schemes reaches 7:1, and borders of controls 3:1 | `test_theme.py` |
| 1 | The theme can be set to system, dark or light, live, and is kept | `test_theme.py`, `test_the_view_menu_sets_and_keeps_theme_and_motion` |
| 2 | With reduced motion the end state is there at once | `test_motion.py` |
| 3 | Every end of a run or a build is told, and only a clean one as a success (TOOL-UIX-090, TOOL-UIX-360) | `test_every_ending_of_a_run_is_told_and_only_a_clean_one_is_a_success`, `test_a_failed_build_names_the_place_and_opens_it`, `test_feedback.py` |
| 4 | Every panel is reachable; docks close, return and are restored; a corrupt layout falls back (TOOL-UIX-110) | `test_layout.py` |
| 4 | Every shortcut triggers its action (TOOL-UIX-380) | `test_each_shortcut_triggers_its_action`, `test_focus_shortcuts_reach_the_three_regions` |
| 5 | Counters, ring and feed follow a run; 10,000 results keep 200 rows (TOOL-UIX-120, TOOL-UIX-210) | `test_run_view.py` |
| 6 | The source shows the line in view, and F8 goes round Results and Build in a stable order (TOOL-UIX-220, TOOL-UIX-250) | `test_source_view.py`, `test_the_problem_keys_go_round_results_and_build_in_a_stable_order` |
| 7 | Each state of the workflow gives the expected card, and each button opens its panel (TOOL-UIX-060, TOOL-UIX-070) | `test_start_page.py`, `test_each_step_of_the_start_page_opens_its_panel` |
| 8 | Every control has a name, the Tab key reaches the main ones, and nothing is cut off at 1024 x 640 (TOOL-UIX-030, TOOL-UIX-340) | `test_accessibility.py` |
| 8 | The views were looked at in dark and light at 1024 x 640, 1280 x 800 and 1920 x 1080, with a real run and a real failed build | `python tools/gui_screens.py` writes them to `build/screens/` |

## Keyboard-driven workflow (WP-GUI-22, TOOL-UIX-380, #145)

`tests/gui/test_keyboard.py` drives scope, run and report with keys alone and pins the Tab order of each panel;
`test_each_shortcut_triggers_its_action` covers every key. File dialogs are the system's own and are replaced in the test.
Not checked with a physical keyboard on a real desktop.

## Review

Three independent reviewers (window state, views, guards and tests) and one checker read the finished change. The
checker confirmed all 22 findings, 20 of them distinct; all were corrected and most have a test of their own. The
serious ones: a run that left out a refused unit, and a build whose tests failed, were both announced as a success;
a run or a build of one project could be shown as the result of the next project opened.

Two more reviewers and a checker then read those corrections and the repair of the first Windows CI failure. All eight
findings were confirmed and corrected. The serious ones: many refused units made the status bar as tall as their number
and pushed the message out of the window; the state and messages of one project stayed when another was opened; a unit
without tests kept a run in which every test passed from being a success. Checking them
showed one more: a run was called a success although a `.tests` file could not be read. It is corrected too. These last
corrections have tests, most of which were seen to fail on the code before, but no review of their own.

A long path or test name in a message no longer widens the window: it wraps at its separators, or is cut with an
ellipsis where there is one line (`test_a_long_path_in_a_message_wraps_and_does_not_widen_the_window`).

## Where it differs from the plan

- `Alt+Home` opens the start page, not `Ctrl+Home`: tables and the tree use that key to go to their first row.
- A test chosen in the live feed opens in Results only when the run has ended; until then Results holds the run before.
- Build stays in the work area instead of the Output panel: its form has eight fields and does not fit there.
- The icons are drawn for this project; no Lucide file is included.
- `slide_splitter` and `flash` are not in `motion.py`. No panel slides open, and the feed's highlight is an ordinary
  animated property: a callback animation made PySide abort when its view was freed.
- A message about a failure stays until it is dismissed (WCAG 2.1 SC 2.2.3). The plan let every message leave.
- **Open report** opens an existing HTML report. **Generate report** (#484) makes the coverage report of one unit from
  its last run (`tests/gui/test_generate_report.py`). Choosing kind and scope remains WP-GUI-20.
- Code is set in the "NL" cut of JetBrains Mono, which has no ligatures: `!=` must look like what is in the file.

## Limits

- `tools/licence-allow.toml` has one entry, setuptools 79.0.* (MIT by its LICENSE file, but not in its metadata). The
  owner confirmed it on 2026-12-24.
- Checked by eye only on the offscreen platform on Windows. Not done: a session on a real Windows desktop with
  animations off, Ubuntu pictures, Linux GNOME with animations off, and a screen reader (NVDA) pass.
- Coverage bars show line coverage. They are not MC/DC, and the 80% hint is not a project threshold.
- A unit whose test timed out has no coverage, so it has no bar.

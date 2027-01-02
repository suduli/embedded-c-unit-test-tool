# ECTT desktop GUI: polish, motion and feedback — implementation plan

Repository: `suduli/embedded-c-unit-test-tool` · Plan written: 2026-12-23 against `main` at `b3c8ba4`
Design source: Claude Doc "Unit test tool: frontend design options" and the "frontend mockups" canvas (directions A Mission Control, B Workbench, C Pipeline).

Direction chosen in the doc: **stay on PySide6 Qt Widgets, LGPL modules only**, use the **Workbench layout** (tree left, work area centre, output below) with the **Mission Control look** (cyber palette, run dashboard), and a **Pipeline start page**. Nothing in the repo argues against this: ADR-001 §3.5 already accepts PySide6, `pyproject.toml` already declares `PySide6>=6.7` as the `gui` extra, and the 8 existing tabs keep working.

---

## 1. Prompt to paste into Claude Code

Copy this block into Claude Code, opened at the repository root on your Windows machine.

```text
You are implementing docs/plans/frontend-implementation-plan.md in this repository, phase by phase.

Before anything else:
1. Read README.md, docs/BRANCHING.md, docs/developer-guide.md, docs/user/gui.md, AGENTS.md or CLAUDE.md if present, and ADR-001 section 3. Their rules override this plan.
2. Read the whole plan file. Ask me the questions in its section 3 ("Decisions to confirm") in ONE message, then work without stopping until the phase is done.

How to work:
- One phase = one GitHub issue = one branch = one worktree = one draft PR, as docs/BRANCHING.md says. Branch from fresh origin/main. Name branches feature/<issue>-<short-name>.
- Do the phases in order. Do not start a phase before the previous one is merged, unless I say so.
- Before coding a phase, run the gates once for a baseline and note any test that already fails.
- Keep changes to the phase's scope. Do not refactor panels the phase does not name.
- All user-facing text goes in the message catalogue (src/ectt/core/text.py, keys gui.*). All colours come from src/ectt/gui/theme.py; tests forbid colour literals elsewhere.
- Every new test file starts with a "# verifies: TOOL-..." or "# implements: TOOL-..." line like the existing tests/gui files, and sets QT_QPA_PLATFORM=offscreen.
- Never add a dependency that the plan's licence table marks Avoid. Run the licence check (Phase 0) before every commit once it exists.
- Run the full gates before each commit (developer-guide.md "The gates"), plus the phase's own checks.
- Commit messages explain why and end with a Co-Authored-By line. New commits only: no amend, no rebase, no force-push, no reset --hard.
- Ask me before: creating GitHub issues, pushing, opening a PR, changing CI workflows, or adding any dependency.
- PR descriptions follow .github/PULL_REQUEST_TEMPLATE.md and use "Refs #<issue>", never Fixes/Closes.
- At the end of each phase, report: what changed (path:line), gate results with their summary lines, screenshots taken, and what is left.
```

Save this plan in the repo as `docs/plans/frontend-implementation-plan.md` (Phase 0 commits it).

---

## 2. What exists today (verified in the repo)

| Item | Where | Notes |
| --- | --- | --- |
| Main window, 8 tabs (Project, Scope, Build, Tree, Results, Coverage, Console, Operations) | `src/ectt/gui/window.py` | `QTabWidget` as central widget; Operations tab is the WP-GUI-01 shell |
| Theme: one palette per scheme, AAA contrast test, follows the OS scheme live | `src/ectt/gui/theme.py`, `tests/gui/test_theme.py` | Fusion style; `TEXT_PAIRS` all ≥ 7:1; no colour literals allowed outside `theme.py` |
| Run with progress and cancel | `src/ectt/gui/treepanel.py` (`QProgressBar`, `progress.total`, `stop()`) | Determinate bar: tests done / total |
| Build with indeterminate bar, elapsed seconds, clickable diagnostics | `src/ectt/gui/buildpanel.py` (`open_diagnostic`) | Engine gives no intermediate build stages |
| Failures open file at line, read-only | `src/ectt/gui/resultspanel.py` (`open_row`) | Line highlighted |
| Coverage per line via `coverage-annotate` | `src/ectt/gui/coveragepanel.py` | |
| Console of engine commands | `src/ectt/gui/consolepane.py`, `commandlog.py` | UIX-240 |
| Text catalogue | `src/ectt/core/text.py` (`_DEFAULT_MESSAGES`, `gui.*`) | Code never embeds user text (TOOL-NFR-190) |
| Gates | `docs/developer-guide.md` | pytest, ruff, mypy, plan_check, trace_check; CI coverage ≥ 80 % |
| No animation, no toasts, no status bar, no keyboard shortcuts | — | This plan adds them |
| Licence | Apache-2.0 (ADR-005); `pyproject.toml` notes PySide6 is LGPL, dynamic linking only | No automated licence check yet (TOOL-LIC-060 open) |

---

## 3. Decisions to confirm (Claude Code asks these once, up front)

1. **Issues:** create one GitHub issue per phase now (titles in each phase), or will you give existing work-package issue numbers?
2. **Theme override:** besides following the OS, add a View menu choice (System / Dark / Light) saved with `QSettings`? It is a user preference, not project state, so TOOL-UIX-320 is not affected. Default: yes.
3. **Fonts:** bundle Inter and JetBrains Mono (SIL OFL 1.1) inside the package? Adds about 1 MB. Default: yes, with the OFL text in `LICENSES/`.
4. **Pygments** (BSD-2-Clause) for syntax colours in the read-only source views: add it to the `gui` extra? Default: yes.
5. **CI:** add the licence check (Phase 0) as a step in `.github/workflows/tests.yml`? Default: yes.

---

## 4. Licence rules for every phase

Allowed: PySide6 modules `QtCore`, `QtGui`, `QtWidgets`, `QtSvg`; Pygments; superqt (BSD-3) if a widget is needed; Lucide icons (ISC) as SVG files; Inter and JetBrains Mono (OFL 1.1).

Never import or add:

| Name | Why |
| --- | --- |
| `PySide6.QtGraphs`, `QtLottie` (Lottie Animation), `QtQuickTimeline`, `QtQuick3D`, `QtVirtualKeyboard`, the QML compiler | GPLv3 only for open-source users (Qt licensing page) |
| `PySide6.QtCharts` | Treat as GPLv3; use painted widgets instead |
| QScintilla | GPL or commercial |
| `PySide6-Fluent-Widgets` / `qfluentwidgets` | GPLv3 |
| Anything with a licence that is not on the allow-list in Phase 0 | TOOL-LIC-020, TOOL-LIC-050 |

PySide6 itself stays dynamically linked; the installer work (WP-PKG-01) must keep the Qt libraries replaceable and list them in the SBOM (TOOL-LIC-030). This plan does not change packaging.

---

## 5. Phases

Each phase: one issue, one branch, one draft PR. Estimated sizes are rough.

### Phase 0 — Guardrails: licence check and banned imports (small)

Issue title: `GUI: automated licence allow-list and banned Qt module check` · Branch: `feature/<issue>-licence-guard` · Requirements: TOOL-LIC-020, TOOL-LIC-050, TOOL-LIC-060

Steps:
1. Commit this plan as `docs/plans/frontend-implementation-plan.md`.
2. Add `tools/licence_check.py`: reads every installed distribution with `importlib.metadata` (no new dependency), takes `License-Expression`, else `License`, else the `License ::` classifiers. An expression with `OR` passes when any alternative is allowed (PySide6 is `LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only`).
   - Allow: MIT, MIT-0, BSD-2-Clause, BSD-3-Clause, ISC, Apache-2.0, PSF-2.0, LGPL-3.0, LGPL-3.0-only, LGPL-2.1, MPL-2.0, Unlicense, OFL-1.1 (and their classifier spellings).
   - Deny: GPL (not LGPL), AGPL, EPL, SSPL, CC-BY-NC, any "no charge" or custom licence.
   - Unknown or missing licence fails, unless listed with a reason in `tools/licence-allow.toml` (name, version range, licence found by hand, reviewer, date).
   - Exit code 1 and a table of offenders on failure; `--json` for CI.
3. Add `tests/core/test_gui_banned_imports.py` (`# verifies: TOOL-LIC-020`): scans `src/ectt/**/*.py` for imports of the banned modules in section 4 and fails with file:line.
4. Add `tests/tools/test_licence_check.py`: unit tests for expression parsing (OR, AND, WITH), allow, deny, unknown, override file.
5. If decision 5 is yes: add a `python tools/licence_check.py` step to `tests.yml` after the dependency install, for both Linux and Windows jobs.

Acceptance:
- `python tools/licence_check.py` passes on a fresh `pip install -e ".[dev,gui]"`.
- Adding a fake GPL package in a test fixture makes it fail.
- Full gates green.

### Phase 1 — Design tokens and the Mission Control palette (small)

Issue: `GUI: design tokens, cyber palette and theme override` · Branch: `feature/<issue>-design-tokens` · Requirements: TOOL-UIX-030, TOOL-UIX-340, TOOL-UIX-360 (contrast for messages)

Steps:
1. In `theme.py`, keep the `Palette` dataclass and add fields: `glow` (focus and run-active halo), `line_mark` (highlighted source line background), `info`, `surface_raised`. Update `DARK` and `LIGHT` to the Mission Control look while every pair stays ≥ 7:1:
   - Dark ground near `#070b12`, panels `#0d1420` / `#121b2a`, text `#e8eef8`, accent cyan `#5ce1e6` with dark text on it.
   - Light ground `#eef2f7`, panels white, text `#0c1220`, accent `#00607a` with white text.
   - Status colours keep the existing roles (`pass_`, `fail`, `error`, `timeout`, `stale`) and must pass on `surface`, `surface_alt` and the new `surface_raised`.
2. Add every new text/background pair to `TEXT_PAIRS`; the existing test then checks them.
3. Add a `MOTION` table in `theme.py` (no Qt needed): `instant=0`, `fast=150`, `normal=200`, `emphasis=300`, `flash=400`, `toast=5000` (ms), and easing names.
4. Fonts (if decision 3 is yes): add `src/ectt/gui/assets/fonts/` with Inter and JetBrains Mono `.ttf`, their `OFL.txt` in `LICENSES/`, `package-data` in `pyproject.toml`, and `theme.load_fonts()` using `QFontDatabase.addApplicationFont`; fall back silently to the system font. Mono font for code, paths and counts.
5. Theme override (if decision 2 is yes): `theme.preference()` and `theme.set_preference("system"|"dark"|"light")` stored with `QSettings("ectt", "gui")`; `install()` honours it and still follows OS changes when set to system. Add a View menu in `window.py` with the three choices (checkable `QActionGroup`).
6. Update `stylesheet()`: 8 px radius on buttons and inputs, 2 px accent focus ring (`:focus`), 44 px minimum height for primary buttons, accent-filled primary button via a dynamic property (`setProperty("primary", True)` and `QPushButton[primary="true"]` in the sheet). Use only palette colours and the spacing scale (the test enforces both).

Tests (`tests/gui/test_theme.py` extended):
- every pair in both schemes ≥ 7:1 (existing test covers new pairs);
- `MOTION` values are integers and `toast` ≥ 4000;
- preference round-trip with a temporary `QSettings` path; unknown value falls back to system;
- fonts load or fall back without raising.

Acceptance: window opens in both schemes with the new palette; switching the View menu changes it live; OS change still followed in "System". Screenshots of the Tree and Build tabs in dark and light attached to the PR (see Phase 8 script).

### Phase 2 — Motion layer with reduce-motion support (small)

Issue: `GUI: motion helpers that honour reduce motion` · Branch: `feature/<issue>-motion` · Requirements: TOOL-UIX-370 (responsive), WCAG 2.1 SC 2.3.3 (AAA, design target)

Steps:
1. New `src/ectt/gui/motion.py`:
   - `reduced() -> bool`: true when any of these says so: the in-app setting (`QSettings` key `reduce_motion`); env var `ECTT_REDUCE_MOTION=1`; on Windows, `SystemParametersInfoW(SPI_GETCLIENTAREAANIMATION=0x1042)` via `ctypes` returns false; on Linux, `gsettings get org.gnome.desktop.interface enable-animations` returns `false` (run once, 1 s timeout, ignore errors). If the installed Qt offers a reduce-motion hint in `QStyleHints`, check it first.
   - `animate(obj, prop: bytes, end, ms, start=None, easing=OutCubic) -> QPropertyAnimation | None`: when `reduced()` or `ms == 0`, set `end` at once and return `None`; else start a `QPropertyAnimation` parented to `obj` with `DeleteWhenStopped`.
   - `fade(widget, show: bool, ms)` using `QGraphicsOpacityEffect` only on small widgets (toasts, badges), never on tables or trees.
   - `flash(callback_set_colour, from_colour, to_colour, ms)` using `QVariantAnimation` for row flashes.
   - `slide_splitter(splitter, sizes, ms)` for panels that open.
2. View menu: checkable "Reduce motion" bound to the setting; status bar shows nothing extra.
3. Rules written as a module docstring: entrances ease out, exits ease in, nothing loops except busy indicators, one region at a time; progress values still update when motion is reduced (only the tween is skipped).

Tests (`tests/gui/test_motion.py`, `# verifies: TOOL-UIX-370`):
- with `ECTT_REDUCE_MOTION=1`, `animate` sets the end value synchronously and returns `None`;
- with motion on, `animate` returns an animation whose `duration()` matches `MOTION`, and after `QTest.qWait(ms + 50)` the property equals `end`;
- `reduced()` never raises when `gsettings` or `ctypes` are missing (monkeypatch).

### Phase 3 — Feedback: status bar, toasts, busy states (medium)

Issue: `GUI: status bar, toasts and run state feedback` · Branch: `feature/<issue>-feedback` · Requirements: TOOL-UIX-090, TOOL-UIX-210, TOOL-UIX-360, TOOL-UIX-370

Steps:
1. New `src/ectt/gui/feedback.py`:
   - `Toast(QFrame)`: title, one line of text, up to two buttons (for example "Show failures"), close button; accessible name and description set; `Esc` closes; stays while hovered or focused; auto-dismiss after `MOTION.toast`; fades in and out through `motion.fade`.
   - `ToastHost`: overlay anchored bottom-right of the main window, stacks at most 3, newest on top, repositions on resize; every toast is also written to the status bar history.
   - `RunChip(QLabel)`: text + icon for Idle, Building, Running N of M, Cancelling, Finished, Failed; colour from palette roles and the state always written as text.
2. `window.py`: add `QStatusBar` with the run chip on the left, a compact progress bar (hidden when idle) and the environment summary (`host · gcc · mcdc`) on the right.
3. Wire existing events, without changing how the panels run commands:
   - Tree run start/progress/finish/cancel → chip, status-bar bar, and a toast on finish: "45 passed, 2 failed, 1 timeout in 5.3 s" with "Show failures" (switches to Results, first failure selected).
   - Build finish → toast "Build succeeded in N s" or "Build failed: N errors" with "Show first error" (calls `BuildPanel.open_diagnostic(0)`).
   - Command that fails to start → error toast naming the command and the remedy (UIX-360 wording from the catalogue).
   If a panel has no signal for an event, add a small `Signal` on that panel (for example `TreePanel.run_finished = Signal(object)`); do not move its logic.
4. Response-time rule, applied everywhere: visible change within 100 ms of any click (pressed/disabled state); determinate progress for work over 1 s when a count is known; elapsed time plus current item plus Cancel for work over 10 s (already true in Tree and Build).
5. All strings in `text.py` under `gui.toast.*`, `gui.status.*`.

Tests (`tests/gui/test_feedback.py`):
- a finished run with known counts shows a toast with the right text and a working "Show failures" button (offscreen, call the slot directly);
- toasts stack to 3 and drop the oldest; `Esc` closes the focused toast;
- with reduce motion on, toasts appear and disappear without animation objects;
- the chip text changes through every state (colour is never the only signal).

### Phase 4 — Workbench layout (medium)

Issue: `GUI: Workbench layout with tree, work area and output docks` · Branch: `feature/<issue>-workbench-layout` · Requirements: TOOL-UIX-110, TOOL-UIX-130, TOOL-UIX-240, TOOL-UIX-380 (keyboard), TOOL-UIX-030

Steps:
1. `window.py` only (panels keep their classes and tests):
   - Left `QDockWidget` "Project tree" holding `TreePanel`.
   - Centre `QTabWidget`: Project, Scope, Coverage, Operations (and later the test editor).
   - Bottom `QDockWidget` "Output" holding a `QTabWidget`: Results, Build, Console.
   - Docks can be closed, moved and restored; View menu lists them; `saveState`/`restoreState` through `QSettings` (user layout preference, not project state).
   - Keep `self.project`, `self.tree`, `self.results`, `self.build`, `self.coverage`, `self.console_pane`, `self.tabs` attribute names so existing tests and connections keep working; add `self.output_tabs`.
2. Toolbar at the top (`QToolBar`, icons from Lucide SVGs in `src/ectt/gui/assets/icons/`, recoloured at load from the palette): Run selected, Cancel, Build, Coverage, Report (disabled until WP-GUI-20), Theme, Reduce motion.
3. Keyboard workflow (UIX-380): `F5` run selected tree nodes, `Shift+F5` cancel, `F7` build, `F8` / `Shift+F8` next and previous problem, `Ctrl+1` tree, `Ctrl+2` work area, `Ctrl+3` output, `Ctrl+F` tree search. Shortcuts listed in a Help › Keyboard shortcuts dialog and in tooltips.
4. Minimum window size 1024 × 640; default 1280 × 800; docks collapse sensibly at the minimum.

Tests (`tests/gui/test_window.py` extended, `tests/gui/test_layout.py` new):
- every existing panel is reachable and visible after `show()`;
- each shortcut triggers its action (call `QTest.keyClick` on the window, offscreen);
- closing and restoring a dock through the View menu works; `restoreState` with a corrupt value falls back to the default layout.

### Phase 5 — Mission Control run view (medium)

Issue: `GUI: run dashboard with pass-rate ring, counters and live feed` · Branch: `feature/<issue>-run-view` · Requirements: TOOL-UIX-210, TOOL-UIX-220, TOOL-UIX-120

Steps:
1. New `src/ectt/gui/runview.py`, a centre tab "Run" shown automatically when a run starts:
   - `PassRing(QWidget)`: painted with `QPainter` (no chart module); value animates with `motion.animate` on a `Property(float)`; text in the centre is the percentage; accessible name "Pass rate N percent".
   - Counter tiles: Passed, Failed, Error, Timeout, Not run, using palette status roles and the mono font; numbers update live.
   - Progress line: "31 of 48 tests done", elapsed time, the test now running (from the existing Tree run progress).
   - Live feed: `QListView` + small model holding the last 200 results, newest first; a new row flashes with `motion.flash` for `MOTION.flash` ms; selecting a failed row opens it in Results at its line.
   - Primary button Run/Cancel bound to the same actions as the toolbar.
2. Data comes only from what `TreePanel` already knows during a run (counts, current test, outcome per test). Add signals on `TreePanel` if needed; no new engine calls (TOOL-UIX-010).
3. Placeholder card "AI triage (later)" off by default behind a `QSettings` flag; it shows nothing until ADR-008 work lands.

Tests (`tests/gui/test_run_view.py`):
- feeding a fake progress sequence updates counters, ring value and feed in order;
- with reduce motion, the ring value equals the final rate immediately;
- selecting a failed feed row calls `ResultsPanel.open_row` with the right row;
- 10,000 feed events keep the model at 200 rows (TOOL-NFR-050 spirit).

### Phase 6 — Problems, source view and coverage polish (medium)

Issue: `GUI: next-problem navigation, highlighted source and animated coverage summary` · Branch: `feature/<issue>-problems-polish` · Requirements: TOOL-UIX-090, TOOL-UIX-220, TOOL-UIX-250, TOOL-UIX-280, TOOL-UIX-360

Steps:
1. Shared read-only `SourceView` (new `src/ectt/gui/sourceview.py`) used by Results, Build and Coverage: line numbers, highlighted target line in `line_mark`, smooth scroll to the line (`motion.animate` on the scrollbar value, 250 ms), Pygments highlighting if decision 4 is yes (mapped to palette roles only, so the no-literal test still passes). Replace the per-panel read-only viewers with it without changing their public methods (`open_row`, `open_diagnostic`).
2. `F8` / `Shift+F8` cycle through failures and diagnostics across Results and Build.
3. Expected and actual shown side by side above the source for a failed assertion; blanks shown as `_` as today.
4. Coverage tab summary: per-unit bars painted in a small `CoverageBars` widget that grow from zero with `MOTION.emphasis`; below 80 % adds the word "low" and the warning role, so colour is not the only signal.
5. Error messages (UIX-360): every failure toast and inline error names the file, the line and a concrete remedy from the catalogue.

Tests:
- `SourceView` highlights the right block and scrolls it into view (offscreen, check `cursorRect` is inside the viewport);
- `F8` order across two panels is stable;
- coverage bars end at the right widths with motion on (after waiting) and off (at once);
- the existing Results, Build and Coverage tests pass unchanged.

### Phase 7 — Pipeline start page (small)

Issue: `GUI: start page with workflow steps and next actions` · Branch: `feature/<issue>-start-page` · Requirements: TOOL-UIX-030, TOOL-UIX-060, TOOL-UIX-070

Steps:
1. New `src/ectt/gui/startpage.py`: six step cards (Project, Scope, Build, Run, Coverage, Report), each with state text (Done, Needs attention, Ready, Waits on previous step), a one-line detail and a button that switches to the right panel.
2. State is read from what the window already holds (open project, environments, last build result, last tree load, coverage loaded). The page never stores state of its own (TOOL-UIX-320).
3. Shown as the first centre tab when no project is open; Home button and `Ctrl+Home` bring it back.
4. Cards appear with a short staggered rise (`MOTION.normal`), skipped when motion is reduced.

Tests (`tests/gui/test_start_page.py`): each combination of known states gives the expected card texts; each card button selects the expected panel.

### Phase 8 — Verification: themes, sizes, accessibility, docs (small)

Issue: `GUI: visual and accessibility verification for the refreshed shell` · Branch: `feature/<issue>-gui-verification` · Requirements: TOOL-UIX-030, TOOL-UIX-340, TOOL-UIX-380

Steps:
1. `tools/gui_screens.py`: opens the window offscreen with a demo project from `tests/` fixtures, grabs PNGs of the Start page, Run view, Tree, Results, Build failure and Coverage, in dark and light, at 1024 × 640, 1280 × 800 and 1920 × 1080, into `build/screens/` (git-ignored). Attach the set to the PR.
2. `tests/gui/test_accessibility.py`: every `QAbstractButton` with no text has an accessible name; every input has a label or accessible name; tab order reaches every primary control; no widget is cut off at 1024 × 640 (check each visible primary button's geometry lies inside the window).
3. Manual checklist in the PR: Windows 11 light and dark, Windows "Animation effects" off, Linux GNOME with animations off, keyboard-only pass through a full run, NVDA reads toasts and the run chip.
4. Update `docs/user/gui.md` (layout, shortcuts, themes, reduce motion, toasts) and add `docs/verification/WP-GUI-01-analysis.md` notes for the shell parts this plan covered.

---

## 6. Gates for every phase (PowerShell)

```powershell
.venv\Scripts\activate
python -m pip install -e ".[dev,gui]"
python tools/licence_check.py           # from Phase 0 on
python -m pytest -q -p no:cacheprovider --cov=ectt --cov-fail-under=80
python -m ruff check src tests
python -m mypy src
python design/trace/plan_check.py
python design/trace/trace_check.py
$env:QT_QPA_PLATFORM = "offscreen"; python -m pytest -q -p no:cacheprovider tests/gui/
```

If a phase changes requirements, the design register or diagrams, regenerate the trace artifacts as `docs/developer-guide.md` says.

---

## 7. Work-package mapping

| Phase | Work packages it advances | Use in PR |
| --- | --- | --- |
| 0 | licence requirements (TOOL-LIC-060) | `Refs #<issue>` |
| 1, 2, 3 | WP-GUI-01 shell, WP-GUI-09 error messaging, WP-GUI-18 non-blocking UI | `Refs` only; record evidence on the WP issue |
| 4 | WP-GUI-01, WP-GUI-05 tree, WP-GUI-07 console, WP-GUI-22 keyboard | same |
| 5 | WP-GUI-06 execution and results | same |
| 6 | WP-GUI-04 build diagnostics, WP-GUI-06, WP-GUI-08 coverage | same |
| 7 | WP-GUI-02 project and environment | same |
| 8 | WP-GUI-01 verification | same |

Merging a PR never closes a work package (PR template rule).

---

## 8. Out of scope for this plan

Nested test-case editor (WP-GUI-10/11), stub view (WP-GUI-12), C source editor (WP-GUI-14), debugger launch (WP-GUI-15), MC/DC condition view (WP-GUI-16), control-flow graph (WP-GUI-17), reports (WP-GUI-20), traceability view (WP-GUI-21), packaging and installer (WP-PKG-01). They plug into the Phase 4 layout later and must follow the same licence rules (for a graph layout use dagre-style code you write, not elkjs; for charts paint with `QPainter`).

If the clean-machine install test (TOOL-INS-120) fails later, the fallback is the 3-day Tauri proof of concept in `docs/proposals/rust-gui-eval/poc-plan.md`; this plan's tokens, motion rules and screen designs carry over.

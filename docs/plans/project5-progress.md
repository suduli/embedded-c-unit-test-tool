# Project 5 progress

| Task | Issue | Branch | PR | State | Next step |
|---|---|---|---|---|---|
| 0.1 | | | | #479 (PR 490) and #494 (PR 509) are not merged | Phases 2, 3 and 7.1 are blocked |
| 0.2 | | main | | 5466 passed, 11 skipped, 1 failed: `test_a_killed_run_keeps_the_results_of_finished_tests` (passes alone); Python 3.11, GCC 14.2 | |
| 1.1 | #508 | docs/508-readme-status | 510 | draft, CI green | review |
| 1.3 | #211 #212 | docs/211-licence-wording | 511 | draft, CI green | review |
| 1.5 | #496 #332 | test/496-tree-coverage | 512 | draft, CI green; both confirmed | review |
| 4.1 | #498 | feature/498-analysis-cache | 513 | draft | review |
| 4.2 | #499 | feature/499-parallel-parse | 514 | draft, stacked on 513 | merge after 513 |
| 1.4 | #376 | chore/376-board-proposal | 515 | this branch | run the script |
| 1.2 | #304 | docs/304-verification-notes | 516 | draft; GUI-02..08, COV-06, COV-10 | review the PARTIAL calls |
| 4.3 | #17 | perf/17-nfr040-measure | 518 | draft; NFR-040 met (2.6 s) | accept or drop the SRS commit |
| 4.4 | #500 | spike/500-reparse | 521 | draft; not wired in | review |
| 4.5 | #501 | feature/501-fallback-navigation | 523 | draft; window part waits on 509 | conflicts slightly with 514 |
| 4.5 | #502 | | | tried: PyPI has no libclang above 18.1.1, pin unchanged; suite 5469 passed | close or wait for a wheel |
| 4.6 | #505 | feature/505-build-run-sanitize | 520 | draft; checkbox waits on 509 | review |
| 4.7 | #503 #504 | | | skipped: NFR-040 is met | |
| 4.8 | #506 | feature/506-clang-mcdc | 522 | draft; reader only | decide on the host config |
| 4.9 | #388 | feature/388-mcdc-text-pdf | 519 | draft | confirm D10 |
| 5.1 | #476 | docs/476-d1-plan | 517 | plan only, stopped | answer its questions |
| 6.1 | #113 | feature/113-reqif-test-links | 524 | draft; the note was wrong, links already round-trip | review |
| 6.2 | #165 | feature/113-reqif-test-links | 524 | draft; no adapter, per-tool search recorded as not confirmed | supply vendor format documents |
| 6.3 | #48 #49 #50 | feature/50-targeted-generation | 528 | draft; CBMC not run; struct parameters still refused | decide the test case format |
| 6.4 | #72 | feature/72-cortex-m-link | 525 | draft; real link test ran in CI | review |
| 6.5 | #44 #121 #122 | feature/44-toolchain-image | 526 | draft; image and workflow never run | run docker build once |
| 6.6 | #45 | feature/45-proprietary-templates | 527 | draft; untested templates, no Green Hills | try on a licensed compiler |
| 6.7 | #77 #78 | docs/77-ext-human-checks | 533 | draft; also changes `sec/untrusted.py` | run the checklists (needs 525) |
| 7.1 | #175 | | | blocked on PR 509 | |
| 7.2 | #176 | feature/176-optional-components | 530 | draft | review |
| 7.3 7.4 | #12 #169 #177 | feature/169-portable-build | 535 | draft; build script never run, no Nuitka comparison | decide the build tool licence |
| 7.4 | #169 | fix/169-package-data | 536 | draft; found while reviewing | review |
| 7.5 7.6 | #170 #171 #173 #174 | feature/170-release-identity | 534 | draft; #172 document written, removal not demonstrated | demonstrate TOOL-INS-070 |
| 8.1 | #197 | feature/197-credential-storage | 531 | draft; no real store written | review |
| 8.2 8.3 | #146 #147 #148 | feature/146-provider-seam | 532 | draft | merge before the rest of 8 |
| 8.2 rest | #149 #150 #151 #159 #160 | feature/149-ai-foundation | 537 | draft, stacked on 532; engine only, fake provider, no product build/run port | merge after 532 |
| 8.4 | #153-#158 | feature/153-ai-features | 538 | draft, stacked on 537; no window or CLI, fake provider | merge after 537 |
| 8.5 | #507 | feature/507-ai-benchmark | 539 | draft, stacked on 538; no model run; acceptance criteria not approved | approve criteria |
| 9.1 | #183 #187 #188 #189 | feature/183-no-overclaim | 529 | draft; classification left OPEN | review |
| 2.1 | #497 | feature/497-gui-stubs | 549 | draft; changes analysis schema 1.8 to 1.9 | approve, merge |
| 2.2 | #484 | feature/484-generate-report | 548 | draft; one unit per report | merge |
| 2.3 | #132 | feature/132-actionable-errors | 551 | draft; Console still prints exit codes | merge after 549 |
| 2.4 | #141 | feature/141-non-blocking | 553 | draft; scope preview and reports still run in the window process | merge after 551 |
| 2.5 | #145 | feature/145-keyboard | 550 | draft, stacked on 548 | merge after 548 |
| 7.1 | #175 | feature/175-licence-policy | 552 | draft; replaces the blocked row above | merge |
| 3.1 | #134 | feature/134-nested-editor | 555 | merged; also changes the engine for member and element paths | |
| 3.2 | #136 | feature/136-ranged-inputs | 557 | merged; TOOL-UIX-010 not met (no CLI for ranges); a float global saved blank loses its tolerance | |
| 3.4 | #137 | feature/137-c-test-editor | 554 | merged; a separate .c test file can be edited but not built | |
| 3.5 | #139 | feature/139-mcdc-detail | 556 | merged; no independence pairs (GCC records none) | |
| 3.3 | #135 | feature/135-stub-view | 558 | draft, CI green; a return value offered for a struct-returning dependency stops the unit build; no enable/disable, argument checks or call order | review |
| 3.6 | #140 | | | blocked: no control-flow-graph provider (TOOL-PAR-070 deferred, #28) | answer the question below |
| 3.7 | #142 | feature/142-justification | 559 | draft, CI green; a header or build-flag change does not lapse a justification; project tree, summary and certification reports ignore them | review |
| 3.8 | #144 #118 | feature/144-trace-matrix | 561 | draft, CI green; refuses the matrix on unreadable or left-out results, but after a source rename it can read `pass` until every environment is rerun; TOOL-UIX-010/330 not met for saving C source, cases from ranges and tree report bytes; links edited by hand | review |
| 3.9 | #138 | feature/138-debugger-launch | 560 | draft, CI green; lldb, the console window and launch.json in VS Code not tried | review |
| 3.10 | #143 | feature/143-report-panel | 562 | draft, CI green; a unit with no test makes every report partial; REP-060/110/120/140/150 not met | confirm the partial rule |

## Waiting on the owner

- #469 rotate API keys.
- D10 (PR 519) replaces the recorded decision of 2026-12-11; confirm.
- D11: approve the D-1 plan (PR 517) before any code.
- NFR limits (PR 518).
- Delete the throwaway branch `probe/506-clang-mcdc` (left in place).
- May a GPL/AGPL build tool with an output exception (PyInstaller, Nuitka) be installed to make releases?
- #50: CBMC needs one value per parameter, so struct parameters need a change to the test case format.
- TASKING and Green Hills compiler options need the vendors' current manuals.
- #152, #161 and #182 wait on you.
- #140: may a builder over libclang's C syntax tree be the control-flow-graph provider (DSN-ANA-040)?

## Found on main during the Phase 3 reviews, not fixed

- Run a selected case on a never fully run unit, then Run all: refused with `unmarked_output_root`, and the tree
  keeps the selected run's counts.
- Windows: coverage fails for a source file name with a non-ASCII letter ("gcov document is not valid UTF-8 JSON").
- Windows: `test-case-show` and `test-case-save` fail on redirected output for text outside the code page; save has
  already written the file.

## Merge check

A throwaway merge of 490 and 509-539, never pushed, passed: 5915 passed, 14 skipped, coverage 96.00 %,
ruff, mypy, plan_check and trace_check clean. It predates the last 538/539 fix.
Conflicts, each resolved by keeping both sides: 523 with 513/514 (`cli/analyze_command.py` imports),
531 and 536 with 509 (`pyproject.toml`). Stacks: 514 on 513; 533 needs 525; 537 on 532, 538 on 537, 539 on 538.

Merge the stacks (513, 514) and (532, 537, 538, 539) with a merge commit, not squash, and check that
each child PR's base is `main` before merging it. 533 already targets `main`.

## Merging Phase 2

Done: 490, 509, 549, 551, 553, 548, 550, 552, 513, 514, 520 and 523 are all merged. The notes below are
the record of how.
Tested order: 549, 551, 553, 548, 550, 552, 513, 514, 520, 523. A local merge of all ten passed
(5966 passed, 13 skipped, coverage 95.98 %). Nothing was tried on a real desktop.

Resolutions needed:
1. **#551 onto #549, `treepanel.py`**
   - In `_read_errors`, use `kept = self._reader.feed(line)`, print `kept`, and add it to `_complaints` if it starts with `ectt: `.
   - After `_reader.finish()` in `_take_output`, also `self._complaints.append(explanation)`.
   - In `_step_finished`, print `ended(code)`, then keep the `refused.emit(...)` block.
2. **#553, `treemodel.py` and `treepanel.py`:** keep both imports (`EngineResult, call` and `explain_fields`) and both sets of new fields.
3. **#553, `enginerun.py` (no textual conflict, but needed)**
   - Add `ERROR_FIELDS_ENV="1"` to the process environment.
   - Return `explain(err.strip())` as the error.
   - Use `explain_fields(...)` for failure to start.
4. **#548, `treepanel.py`**
   - Keep #553's loading block. `_show_loaded` tells the error, calls `_adopt(tree)` and returns `tree is not None`.
   - The `_run` guard is `self.tree is None or self._process is not None or self.loading or not self.take_analysis()`.
5. **#548, `window.py`**
   - Connect both sets of signals.
   - Cancel is enabled when a tree load or an Operations command is running.
   - `cancel()` does `cancel_load()` if loading, else `_stop_operation()`.
   - `_report_source` returns `busy` while `tree.loading`.
   - `_start` keeps `ask_for_error_fields`, the reader reset and `_done`/`_stopped`. It calls `_busy(True)` and `_refresh_actions()` before `process.start`.
   - `_failed` calls `_ended(False)`, and `_ended` calls `_busy(False)`.
6. **#513, `ana/persist.py`:** take #513's `unit_from_parsed(item)`, then add `external_prototypes=extracted.external_prototypes` inside that function. Taking #513's side alone silently breaks `--stubs auto`.
7. **#523, `cli/analyze_command.py`:** keep both imports (`navigation_symbols` and the cache and schema ones).
8. **Tests, after #553 meets #548, #549 and #550:** they must wait for the now asynchronous load.
   - `test_generate_report.py`: use `assert window.tree.wait_loaded() and ...` for the first check, and wait for `not running and not loading`.
   - `test_keyboard.py`: the same wait.
   - `test_tree_run_stubs.py`: assert `panel.wait_loaded()` after the run, and wait on `loading` for the second run.

**Suggested merge order:** #549, #551, #553, #548, #550, #552, #513, #514, #520, #523. This is the order the resolutions above were tested in. #548 must precede #550, and #513 must precede #514. If you squash-merge, merge main into each stacked branch after its base lands. Whoever merges #553 and later has to apply the edits above on those branches.

## Merging Phase 3 batch 1

Done on 2026-12-25 at e5faea6; its tree is the one checked below. Batch 2 is below.

A local `--no-ff` merge of 555, 557, 554 and 556 into main at df18251 had no conflicts and passed: 6045
passed, 13 skipped, coverage 96 % (tree 2e4f1e1), ruff, mypy, plan_check, trace_check and licence_check clean.
Nothing was tried on a real desktop.

Order: 555, 557, then 554 and 556. Squash-merging 555 makes 557 conflict in `docs/user/gui.md`,
`core/text.py` and `gui/caseeditorpanel.py`: merge main into its branch and, if 557 goes in right after
555, keep the #136 side of all three. Leave the sentence "the window does nothing a terminal cannot"
(commit f6e8a1f) out of the squash message: it is false.

## Merging Phase 3 batch 2

Not merged. Tested locally in the order 558, 560, 562, 559, 561 on main at e5faea6: 6177 passed,
15 skipped, coverage 96 % (tree f7b322d), ruff, mypy, plan_check, trace_check and licence_check clean. Heads: 2aae663,
37b5a65, 0b843b8, 10700e2, 80e71b5. Nothing was tried on a real desktop.

1. 558, 560 and 562 merge without conflicts.
2. **559** conflicts in `docs/user/commands.md`, `api/catalogue.py`, `cli/dispatch.py`, `cli/test_case_commands.py`
   and `core/text.py`; keep both sides. `catalogue.py` needs the first argument tuple closed with `)` before the
   second. In `test_case_commands.py` keep `_EDIT_KEYS` with `stubs` and 559's `_NOT_IN_A_VALUE`, then remove the
   unused `Mapping` import.
3. **561** conflicts in `docs/user/gui.md`, `core/text.py`, `gui/window.py` and `rep/tree.py`. Keep both gui.md
   sections, both sets of messages, both tabs in `window.py` (panel, tab list, spacing, tree listeners) and both new
   fields in `tree.py` (`execution` and `lost`).

After each squash merge, merge main into the next branch before merging it.

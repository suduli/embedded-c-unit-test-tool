# Project 5 progress

| Task | Issue | Branch | PR | State | Next step |
|---|---|---|---|---|---|
| 0.1 |  |  |  | #479 (PR 490) and #494 (PR 509) are merged |  |
| 0.2 | | main | | 5466 passed, 11 skipped, 1 failed: `test_a_killed_run_keeps_the_results_of_finished_tests` (passes alone); Python 3.11, GCC 14.2 | |
| 1.1 | #508 | docs/508-readme-status | 510 | merged |  |
| 1.3 | #211 #212 | docs/211-licence-wording | 511 | draft, CI green | review |
| 1.5 | #496 #332 | test/496-tree-coverage | 512 | draft, CI green; both confirmed | review |
| 4.1 | #498 | feature/498-analysis-cache | 513 | merged |  |
| 4.2 | #499 | feature/499-parallel-parse | 514 | merged |  |
| 1.4 | #376 | chore/376-board-proposal | 515 | this branch | do not run the script as written (see below) |
| 1.2 | #304 | docs/304-verification-notes | 516 | draft; GUI-02..08, COV-06, COV-10 | review the PARTIAL calls |
| 4.3 | #17 | perf/17-nfr040-measure | 518 | draft; NFR-040 met (2.6 s) | accept or drop the SRS commit |
| 4.4 | #500 | spike/500-reparse | 521 | draft; not wired in | review |
| 4.5 | #501 | feature/501-fallback-navigation | 523 | merged; the Scope tab lists fallback functions |  |
| 4.5 | #502 | | | tried: PyPI has no libclang above 18.1.1, pin unchanged; suite 5469 passed | close or wait for a wheel |
| 4.6 | #505 | feature/505-build-run-sanitize | 520 | merged, checkbox included |  |
| 4.7 | #503 #504 | | | skipped: NFR-040 is met | |
| 4.8 | #506 | feature/506-clang-mcdc | 522 | draft; reader only | decide on the host config |
| 4.9 | #388 | feature/388-mcdc-text-pdf | 519 | draft | confirm D10 |
| 5.1 | #476 | docs/476-d1-plan | 517 | plan only, stopped | answer its questions |
| 6.1 | #113 | feature/113-reqif-test-links | 524 | draft; the note was wrong, links already round-trip | review |
| 6.2 | #165 | feature/113-reqif-test-links | 524 | draft; no adapter, per-tool search recorded as not confirmed | supply vendor format documents |
| 6.3 | #48 #49 #50 | feature/50-targeted-generation | 528 | draft; CBMC not run; struct parameters still refused | decide the test case format |
| 6.4 | #72 | feature/72-cortex-m-link | 525 | merged; the link is tested in CI, the start-up copy has not been run | run it on a simulator or board |
| 6.5 | #44 #121 #122 | feature/44-toolchain-image | 526 | merged; image and workflow never built or run | run docker build once |
| 6.6 | #45 | feature/45-proprietary-templates | 527 | draft; untested templates, no Green Hills | try on a licensed compiler |
| 6.7 | #77 #78 | docs/77-ext-human-checks | 533 | merged; also changes `sec/untrusted.py`; the checklists have never been run | run them on a simulator or board |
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
| 2.1 | #497 | feature/497-gui-stubs | 549 | merged; analysis schema is now 1.9 |  |
| 2.2 | #484 | feature/484-generate-report | 548 | merged; one unit per report |  |
| 2.3 | #132 | feature/132-actionable-errors | 551 | merged; Console still prints exit codes |  |
| 2.4 | #141 | feature/141-non-blocking | 553 | merged; scope preview and reports still run in the window process |  |
| 2.5 | #145 | feature/145-keyboard | 550 | merged |  |
| 7.1 | #175 | feature/175-licence-policy | 552 | merged |  |
| 3.1 | #134 | feature/134-nested-editor | 555 | merged; also changes the engine for member and element paths | |
| 3.2 | #136 | feature/136-ranged-inputs | 557 | merged; TOOL-UIX-010 not met (no CLI for ranges); a float global saved blank loses its tolerance | |
| 3.4 | #137 | feature/137-c-test-editor | 554 | merged; a separate .c test file can be edited but not built | |
| 3.5 | #139 | feature/139-mcdc-detail | 556 | merged; no independence pairs (GCC records none) | |
| 3.3 | #135 | feature/135-stub-view | 558 | merged; stubbing cannot be switched off per function; only integer and enum arguments are compared | |
| 3.6 | #140 | | | blocked: no control-flow-graph provider (TOOL-PAR-070 deferred, #28) | answer the question below |
| 3.7 | #142 | feature/142-justification | 559 | merged; project tree, summary, certification and `report-generate` reports ignore justifications (the `report-generate` HTML was fixed in PR 563) | |
| 3.8 | #144 #118 | feature/144-trace-matrix | 561 | merged; refuses the matrix on unreadable or left-out results, but after a source rename it can read `pass` until every environment is rerun; TOOL-UIX-010/330 not met for saving C source, cases from ranges and tree report bytes; links edited by hand | |
| 3.9 | #138 | feature/138-debugger-launch | 560 | merged; lldb, the console window and launch.json in VS Code not tried; Debug can leave earlier results stale | |
| 3.10 | #143 | feature/143-report-panel | 562 | merged; a unit with no test makes a report that covers it partial; a case whose unit is in no environment is left out and the report still says `partial: no` (mistyped or re-spelled units were fixed in PR 563); REP-060/110/120/140/150 not met, REP-070 partly | confirm the partial rule |

## Merged since the merge check

Squash merges, all branches kept. The "Tests" run on main passed at 41a7782.

| PR | Commit on main | What |
|---|---|---|
| 564 | 4e682df | timing test on a coarse file clock |
| 526 | b1fe6e0 | toolchain image and CI example |
| 566 | 5afc3b5 | #565: `typedef`'d anonymous enum in a header-less harness |
| 568 | aec67ba | #567: `typedef`'d anonymous struct used only through a pointer |
| 570 | 658b3d1 | #569: layout of packed records in a header-less harness |
| 510 | 7938973 | README status (#508) |
| 573 | 957ec25 | #571: Windows cancel test failing on a reused process id |
| 525 | d87f405 | Cortex-M link (#72) |
| 533 | 41a7782 | hardware checklists and result-line parsing (#77, #78) |

The run on 658b3d1 failed one timing test (WinError 87); 573 fixed it.

## Waiting on the owner

- `tools/board/apply-board-updates.ps1` is out of date, checked 2026-12-27. It moves #332 to Done although the
  issue says to keep it open until independent verification, and the board's auto-close workflow may then close
  it. It would add checklist lines that #500 already has, and `-Checked` marks #496 Done without checking that
  PR 512 is merged. Work merged after 2026-12-24 has no row. Refresh it before any `-Apply`.
- #469 rotate API keys.
- D10 (PR 519) replaces the recorded decision of 2026-12-11; confirm.
- D11: approve the D-1 plan (PR 517) before any code.
- NFR limits (PR 518).
- Delete the throwaway branch `probe/506-clang-mcdc` (left in place).
- May a GPL/AGPL build tool with an output exception (PyInstaller, Nuitka) be installed to make releases?
- #50: CBMC needs one value per parameter, so struct parameters need a change to the test case format.
- TASKING and Green Hills compiler options need the vendors' current manuals.
- #152, #161 and #182 wait on you.
- #142: `design/SDD-003-data-model.md` binds a justification to the justified source region; main now binds it to
  what the unit was compiled from (PR 559), so the two disagree. Proposed wording: "a justification is bound to the digest of what the unit is
  compiled from: flags, defines, the project files it includes and the argument files". Approve it or say which you want.
- #140: may a builder over libclang's C syntax tree be the control-flow-graph provider (DSN-ANA-040)?

## Found on main during the Phase 3 reviews, not fixed

The `@file` item and the two report items below are fixed on main by PR 563, merged 2026-12-27. The
`typedef`'d anonymous enum found while reviewing 526 is fixed by PR 566.

- Run a selected case on a never fully run unit, then Run all: refused with `unmarked_output_root`, and the tree
  keeps the selected run's counts (the status line still says the run finished).
- Windows: coverage fails for a source file name with a non-ASCII letter such as ö ("gcov document is not valid
  UTF-8 JSON").
- Windows: `test-case-show` and `test-case-save` fail on redirected output for text outside the code page; save has
  already written the file. `analyze` fails the same way for such a unit name.
- A test whose expected return is written as `ectt_actual_value`, the harness's own name, compares the result with
  itself and passes. Argument checks (`expect_args`) use the same comparison.
- A flag changed inside an `@file` passed to `--cflags` leaves the tree's results current and passing until the unit
  is run again.
- `docs/user/gui.md` says the window does nothing a terminal cannot; the ranged inputs of 3.2 have no command.
- `report-generate` ignores justifications: a line `coverage-annotate` shows as justified reads uncovered.
- A report reads `partial: no` while a case whose unit is in no environment is left out. For a mis-cased unit
  `trace-matrix` refuses over the same project.
- Seen while reviewing PR 563 and left as they are: a specs file taken in with `%include`, and a nested `@file`
  whose name holds a no-break space, are not watched; with `-B` a bare `-specs=name` is looked for in the working
  folder first; a deleted or older-dated source leaves coverage shown as current while results go stale; an environment
  that spells a unit unlike the disk makes a report partial with no note; "nothing to report" does not name the cases
  that caused it; a case naming `calc.h.` on Windows, or an existing file that is no C source or header, leaves a report
  complete; a header outside the project is not watched at all.

## Merge check

This is the record from before the merges above; of these twelve drafts, 510, 525, 526 and 533 are now on main.

2026-12-28: a throwaway `--no-ff` merge, never pushed, of twelve drafts into main at 90a2491 (local commit
754c75d), in this order and with no conflicts: 510 f302c2a, 511 e906d43, 512 a5c31ad, 521 51800ec, 524 f20bfed,
525 76f60eb, 526 124c6f1, 527 fdd14bd, 529 7bcf75f, 531 3f8b401, 533 ce60bd5, 536 7979956. Windows only, with the
`credentials` extra installed. The merged CI workflow has never run. The other open drafts were not part of it.

Result: 6321 passed, 16 skipped, 1 failed, coverage 96 %; ruff, mypy (also `--platform linux`), plan_check,
trace_check and licence_check clean. The Arm link test of 525 was skipped (no `arm-none-eabi-gcc` here).

The failed test came with 563, not with a draft, and no draft touches the code it tests:
`test_coverage_from_before_a_header_that_only_a_later_run_read_is_not_counted[it-measures]` writes a header
5-21 ms after a coverage file and needs the two timestamps to differ. Setting them equal gives the same
assertion; alone it passed 8 times. Fixed in PR 564, below.

Found by reading the merged tree, to fix before merging (526 and 533 have since been fixed, see below):

- **526:** `docker/Dockerfile.toolchains` copies `LICENSE` but not `LICENSEES` or `LICENSES/`, so the image would
  install the bundled fonts without their licence texts. The example workflow also reads `compile_commands.json`,
  which no step creates and neither the example nor the container page asks for.
- **533:** both hardware checklists tell the tester to call `ectt_test_<name>()`, which a harness with generated
  cases does not have. A float expectation also needs `snprintf`, which the recipe's `ECTT_STREAM_WRITE` define
  and `-nostdlib` link leave out. For hand-written tests the recipe also omits `ectt_run_setup` and
  `ectt_run_teardown`, so stubs and state are not reset between tests as they are on the host.

Smaller: 526's example and container page still say the unit needs a header (not true since 543); 533 says `main`
never returns (the start-up code is what loops); 527 leaves the WP-TCH-01 note saying an empty `coverage.kinds`
is rejected; 531's docstring says configuration keeps the credential name (nothing does yet), and the dependency
audit does not install its `credentials` extra. 526's example installs ectt unpinned and restores the analysis
cache by key prefix; the cache is keyed on version 0.1.0, so it can serve old analysis after an ectt update.

Fixed afterwards on the drafts' own branches, with nothing merged:

- **Timing test:** PR 564 (`e5d84b4`) sets the header's time just after the coverage file's. The product rule
  is unchanged.
- **526** (`0ddbaf6`): the image copies `LICENSEES` and `LICENSES/`; the example writes `compile_commands.json`
  when there is none, pins ectt and keys its cache on that commit; the docs say `build-run` needs the same
  compiler options in `--cflags`, and no longer require a header.
- **533** (`243eac2`): the checklists call generated and hand-written tests correctly, pass the output define
  with `-include`, state the recipe's limits (integer expectations, only stub settings reset between tests, one
  unit per image) and regenerate before expecting a broken value to fail. The recipe was built and run
  freestanding on x86-64; the Arm link, the simulators and probes are not tried.

The smaller notes on 527 and 531 are not changed.

Second run, the same day: the same merge with these heads, and 564 added last, on main at 90a2491 (local commit
4141fe3, never pushed), had no conflicts: 6325 passed, 16 skipped, none failed, coverage 96 %; ruff, mypy (also
`--platform linux`), plan_check, trace_check and licence_check clean. Merge 564 first: until it is on main, the
timing test can fail at random in the other drafts' checks.

Stacks still open: 537 on 532, 538 on 537, 539 on 538.

Merge the stack (532, 537, 538, 539) with a merge commit, not squash, and check that each child PR's base is
`main` before merging it.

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

Done on 2026-12-26 at e23071c, in the order 558, 560, 562, 559, 561, with main merged into each branch before
its squash merge. The resulting tree (64a493a) is the one tested beforehand: 6258 passed, 15 skipped, coverage
96 %, ruff, mypy, plan_check, trace_check and licence_check clean (a first run failed one load-sensitive timing
test, `test_reexecute_isolated_reports_a_hang_as_a_timeout`; the rerun was clean). Nothing was tried on a real
desktop. The notes below are the record of the conflicts.

1. 558, 560 and 562 merge without conflicts.
2. **559** conflicts in `docs/user/commands.md`, `api/catalogue.py`, `cli/dispatch.py`, `cli/test_case_commands.py`
   and `core/text.py`; keep both sides. `catalogue.py` needs the first argument tuple closed with `)` before the
   second. In `test_case_commands.py` keep `import re`, `_EDIT_KEYS` with `stubs` and `call_order`, and
   `_NOT_IN_A_VALUE`; drop the unused `Mapping` import.
3. **561** conflicts in `docs/user/gui.md`, `core/text.py`, `gui/window.py` and `rep/tree.py`. Keep both gui.md
   sections, both sets of messages, both tabs in `window.py` (panel, tab list, spacing, tree listeners) and both new
   fields in `tree.py` (`execution` and `lost`). Join its two `collections.abc` imports into one line.

The follow-up for the two report items and the `@file` item under "Found on main" was PR 563, merged 2026-12-27.

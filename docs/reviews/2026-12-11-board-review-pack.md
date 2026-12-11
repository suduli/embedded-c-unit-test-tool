# Board review pack (TASK-024), 2026-12-11

Covers the review of GitHub Project #5 that ended on this date. The task was written for an
overnight queue; token counts and discard commands do not apply and are left out.

## Outcome

- Accepted items are closed with their evidence on each issue; most acceptance is at library level.
- Deferred items are marked on each issue and sit in Backlog.
- CI now also scans dependencies, and compiles a generated harness with the ARM and RISC-V GNU
  toolchains.

## Mistakes made during the review

- Pull requests 405 and 408 were merged while checks were still running; both passed afterwards.
- The owner was told that there was no MC/DC threshold setting and that no command passed MC/DC
  detail to the HTML report. Both exist; notes and issues were corrected.
- One question about the test-generation engine said it was undecided; ADR-003 had accepted CBMC.

## Not proven

- No command builds and runs a user's tests end to end.
- CBMC is not run in CI, and its adapter has never run on Windows.
- Nothing has run on a simulator or on hardware.
- The debugger launch does not stop in the function with the `gdb` on GitHub's Windows runner, which
  splits quoted arguments; the test skips there and the defect is not fixed.
- Accepted verification notes cited two mistyped ids (`TCM-050`, `TCM-130`; corrected later the same
  day), which the SRS does not define
  (`docs/id-check-baseline.md`).
- `PLAN-001` still lists ADR-003 as open.

## Still open

| Items | State |
|---|---|
| #304 (TASK-016) | deferred by the owner |
| #17, #18, #29, #44, #45, #46 and the deferred packages | deferred by the owner |
| #48 | In Progress: CBMC increment 1 merged, the rest deferred |
| Epics and component stories with a deferred child (E08 and #278 among them) | left open for that reason |
| #313 | its pull request, 428, was still waiting on CI when this was written |
| #208 | not started: marked "Do not start" |
| #395, #396 | outside the epics; not touched |

## Next

See [`docs/proposals/next-phase-20261211.md`](../proposals/next-phase-20261211.md): the first
recommendation is a command that builds and runs a generated harness on the host.

## Merged pull requests in this review

- #397 `0a14b9c` WP-PRJ-02: remove the write-only sharded layout; keep concurrent edits local (TOOL-PRJ-060)
- #398 `30d45ed` CLI: run the published commands from the entry point (WP-CLI-01)
- #399 `cc00c7a` WP-CORE-07: command reference and externalised command-line text
- #400 `85181f3` WP-CORE-05: measure the performance, scale and memory envelope
- #401 `0c6a27d` WP-PRJ-04: add the project-check command (TOOL-PRJ-090)
- #402 `f596caf` WP-PRJ-05: add archive-export and archive-verify (TOOL-PRJ-100, 110)
- #403 `c380401` WP-CORE-08: gate CI on 80% line coverage (TOOL-NFR-140)
- #404 `9e22560` WP-CORE-04: add the version command (TOOL-INS-110)
- #405 `1a9273f` WP-PRJ-05 note: archived YAML sections are parsed documents
- #406 `3f33838` WP-ANA-05: cyclomatic complexity in the analysis model, schema 1.8 (TOOL-PAR-120)
- #407 `c0910b8` WP-ING-02: import Keil, IAR and Eclipse/STM32CubeIDE projects (TOOL-ING-080)
- #408 `aee99f3` WP-ING-07: document the link plan format in SDD-003
- #409 `2e06986` WP-TCH-03: compile a generated harness with real cross-compilers in CI (TOOL-TCH-030)
- #410 `ee7725a` TASK-106: detect host compilers and report their versions (compiler-check)
- #411 `e3ed942` WP-ANA-07: analyze command, the multi-file analysis driver (TOOL-PAR-130)
- #412 `dffe4d0` Proposal: CBMC adapter for automatic test generation (not approved yet)
- #413 `95569b9` WP-ATG-02: CBMC adapter, increment 1 (TOOL-ATG-020, ATG-010)
- #414 `3eb11c6` WP-GEN-01: record that TOOL-HAR-040 is no longer blocked
- #415 `84eecab` WP-EXH-04: the debugger launch now stops at the function under test (TOOL-EXE-070)
- #416 `88a3e85` WP-BLD-03: record the real cross-compile evidence (compile only)
- #417 `4edfcaf` WP-EXH-01: name non-ASCII and oversized digits instead of raising ValueError
- #418 `cfdbf9d` WP-COV-05: bring the MC/DC verification note up to date
- #419 `5931208` PLAN-001: run-integrity exit criteria for WP-EXH-01 and WP-CBT-01 (T-14)
- #420 `84f4ba0` Fix a flaky host-compiler test on slow runners
- #421 `f3f2d21` WP-SEC-09: dependency vulnerability scanning in CI (TOOL-SEC-100)
- #422 `b3932ef` TASK-017: refresh the subsystem tracker's work-package statuses
- #423 `7952989` TASK-018: docs HTML audit and fixes
- #424 `40faaf9` TASK-019: README status and developer guide
- #425 `008c0df` TASK-020: id consistency checker
- #426 `9971eb7` TASK-021: branch and pull-request audit (report only)
- #427 `e05952f` TASK-022: dependency and licence audit (report only)
- #429 `f56f90d` T-02: adopt the no-import rule under ADR-005

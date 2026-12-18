# Coverage gaps implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox syntax for tracking.

**Goal:** Expose existing coverage metrics clearly and produce fresh gcov evidence through host execution.

**Architecture:** Preserve existing metric and report semantics. Extend tree aggregation and optional HTML presentation, and add opt-in gcov collection to host build/run.

**Tech Stack:** Python 3.11+, GCC/gcov, PySide6, pytest.

**Spec:** [483 coverage design](2026-12-18-483-coverage-design.md)

## Global Constraints

- Preserve the original detached checkout and all untracked files.
- Work under #483 on Project #5 and branch `codex/fix-483-coverage`.
- Missing metrics never become invented 100%; MC/DC independence and line execution remain separate.
- Use existing message catalog for new desktop/CLI text; deterministic escaped standalone HTML.
- No merge or deployment; implementation does not grant owner acceptance.

## Review Focus

- Repeated runs and multi-document coverage must not inflate denominators.
- Stale, missing and ambiguous source mappings must not acquire coverage.
- Missing, mismatched or failing gcov must not leave old evidence standing for a new run.
- Coverage-less and zero-denominator inputs must remain meaningful.
- Unsupported MC/DC and incomplete independence must never become full coverage.

## Testing Contract

TDD applies to each task: write meaningful failing behavioral tests, observe failure on the unchanged implementation, implement, then run the focused tests to green. Real GCC/gcov integration is required for the producer; mocks alone cannot establish collection acceptance. Existing fixture-based engine tests establish aggregation and report behavior. Baseline focused coverage/report/tree suite: 740 passed at the reviewed base. Run the full regression suite plus lint and type checks before the final commit. Record skipped/unavailable checks separately from passes. User authorized execution in this session; these criteria are a concrete implementation contract, with final owner acceptance still pending.

### Task 1: Tree metrics

**Files:** `src/ectt/rep/tree.py`, `src/ectt/gui/treemodel.py`, `src/ectt/gui/treepanel.py`, focused tree tests.
**Interfaces:** Consume current gcov documents; produce additive branch/function counters alongside legacy line fields, aggregating unit counts once.

- [x] Add failing tests for branch/function totals, repeated records, stale documents, empty metrics and parent sums.
- [x] Retain and merge backend records, use existing metrics, expose tree columns and percentages.
- [x] Run tree engine, CLI and GUI model tests.

### Task 2: Host coverage collection

**Files:** `src/ectt/bld/hostcoverage.py` (new), `src/ectt/cli/build_run.py`, catalogue registration and focused producer tests.
**Interfaces:** Add `build-run --coverage`; collect fresh validated gcov JSON in the existing output folder and expose collection status in command output.

- [x] Add failing real compiler and failure-path tests, including repeated-run freshness and missing/mismatched tools.
- [x] Probe tools, instrument supported coverage, collect only new run artifacts, report errors without hiding test results.
- [x] Run build/run regressions and real GCC integration.

### Task 3: HTML clarity and source annotation

**Files:** `src/ectt/rep/html.py`, `src/ectt/cli/coverage_run.py`, focused HTML/CLI tests, `docs/user/coverage.md`.
**Interfaces:** Optional per-unit metric mapping to `render_html`; keep report serialization stable. MC/DC remains the existing `McdcResult`.

- [x] Add failing tests for labeled metrics, percentages, empty test state, source independence indicator, and unavailable MC/DC.
- [x] Implement report layout, legends and independent MC/DC indicator while retaining line semantics.
- [x] Run report/coverage tests and inspect generated screenshots where tooling permits.

### Task 4: Integration and final review

- [x] Verify a real instrumented host run is read by project-tree and coverage-annotate.
- [x] Run full pytest suite, lint and type checks; record exact outcomes and limitations.
- [x] Review final diff; fix material defects and update #483 with evidence and acceptance status.
- [x] Commit verified changes with co-author attribution; do not merge.

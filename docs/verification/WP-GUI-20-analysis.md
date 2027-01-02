# Verification Analysis Note — WP-GUI-20 (report viewing in the application)

Analysis evidence for TOOL-UIX-300. Status: **partly implemented**: the reports that can be made from a project's own
results are made and read in the window; the others are listed below as not met. Work item: #143.

## Acceptance criteria

Taken from TOOL-UIX-300 and TOOL-UIX-010. Tests are in `tests/gui/test_reports_panel.py`.

| # | criterion | evidence |
|---|---|---|
| 1 | Each kind reports the outcomes the project tree shows, from a real build and run | `test_every_kind_reports_what_the_project_tree_shows` |
| 2 | A result older than its case is not reported as run, and the report says it is partial | `test_a_result_older_than_its_case_is_not_reported_as_run` |
| 3 | One unit or all of them; a kind with no data is refused, not written as a clean report | `test_scope_and_refusals` |
| 4 | Each kind is made and shown in the window; earlier reports are listed and reopened | `test_the_panel_generates_shows_and_lists_each_kind` |
| 5 | A refused report leaves no earlier one on screen | `test_a_report_that_is_refused_shows_nothing_old` |
| 6 | A file that cannot be read, or a source deleted since the run, makes the report partial and fails nothing | `test_what_cannot_be_read_makes_the_report_partial`, `test_a_source_deleted_since_the_run_is_listed_as_not_available` |
| 7 | A unit of the scope with no test, or no measured coverage, makes the report partial and is named | `test_a_unit_with_no_test_or_no_coverage_is_not_left_out_in_silence` |

## Report formats of SRS section 15

| format | made by | read in the window |
|---|---|---|
| JUnit XML (REP-010) | `report-generate --kind junit` | yes, as text |
| Cobertura XML, LCOV (REP-020) | `report-generate --kind cobertura`, `lcov` | yes, as text |
| Combined HTML with annotated source (REP-030, REP-040) | `report-generate --kind html` | yes, simplified |
| MC/DC detail in HTML (REP-050) | **Generate report** (`coverage-run --html`) | yes, from Recent reports, simplified |
| PDF (REP-080) | `report-generate --kind pdf` | yes (QtPdf) |
| Plain text | `report-generate --kind text` | yes |
| Certification (REP-060, scope statement REP-140) | **not met**: needs claims, traceability and criteria no command collects | no |
| Summary across units, targets, toolchains (REP-110) | **not met**: one environment at a time | no |
| Coverage trend (REP-120) | **not met**: needs a history of runs | no |
| From archived results (REP-150) | **not met** here | no |

## Limits

- No report over the whole project: the scope is one environment, or one of its units.
- A unit's notes (a failed or unfinished build, stale results) and what could not be read are printed by the command
  and shown in the window. The HTML, PDF and text files only say `partial: yes`; the JUnit XML, LCOV and Cobertura
  XML files have no place for it.
- A file that cannot be read in another environment also marks a report partial: the tree does not say whose it is.
- The coverage figures of a report, LCOV and Cobertura XML included, list measured units only. An unmeasured unit is
  named in the command output and the window, not in the file.
- JUnit XML, LCOV and Cobertura XML carry no tool version, compiler, target or time, so TOOL-REP-070 is **not met**
  for them.
- No report names what its scope leaves out, which TOOL-REP-140 asks for.
- The compiler is recorded as the run records it; a host run records `gcc` without a version, so TOOL-REP-070 is
  not fully met for HTML, PDF and text either.
- The window's HTML view is Qt rich text: the report's own style sheet is not applied, apart from the source line
  colours.
- The recent list is the `reports` folder itself. There is no command that lists it; a folder listing is the same.
- Seen while testing, not changed: the PDF renderer writes `Page N of M` a few lines below the last line rather than
  at the foot of the page, where it can overprint text.
- Rendered offscreen or grabbed to an image; not driven by hand.

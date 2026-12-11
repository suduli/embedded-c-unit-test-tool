# id_check baseline (TASK-020), 2026-12-11

`python tools/id_check.py` reports 3 dangling and 0 duplicate ids, so it exits 1.
They are recorded here, not fixed. It is not part of CI.

| Id | Referenced in |
|---|---|
| `DSN-AIF-160` | `EXEC-PLAN-001-unified-execution-plan.md` |
| `TOOL-TCM-050` | `docs/verification/WP-TCM-03-analysis.md` |
| `TOOL-TCM-130` | `docs/verification/WP-TCM-05-analysis.md` |

Not checked: ids inside `tests/` (tests invent ids), HTML files, and ranges
written in shorthand such as `NR-17..19` beyond their first id.

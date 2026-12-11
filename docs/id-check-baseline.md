# id_check baseline (TASK-020), 2026-12-11

`python tools/id_check.py` reports 1 dangling and 0 duplicate ids, so it exits 1.
It is recorded here, not fixed. It is not part of CI. Two mistyped TCM ids found on the
same day were corrected to `TOOL-TCD-050` and `TOOL-TCD-130`.

| Id | Referenced in |
|---|---|
| `DSN-AIF-160` | `EXEC-PLAN-001-unified-execution-plan.md` |

Not checked: ids inside `tests/` (tests invent ids), HTML files, and ranges
written in shorthand such as `NR-17..19` beyond their first id.

# WP-PRJ-02 — Analysis: diff-stable storage for concurrent edit

2026-12-11 · replaces the 2026-11-18 note, which described a `shards/` store that has been removed.

## Acceptance criteria

PLAN-001 §5.4 records none for this package. Drafted from TOOL-PRJ-030, TOOL-PRJ-060 and
SDD-003 §2–3, and posted on issue #21.

| AC | Statement |
|---|---|
| AC-1 | No `shards/` layout remains (`ShardStore`, `layout=`, `read_shards`). |
| AC-2 | `git merge` accepts edits to different units, different cases of one unit, and cases added apart; it conflicts on two edits to one value. |
| AC-3 | `.tests` cases are written in stable id order. |
| AC-4 | Opening an older project still reports what migration is required. |

## Why the sharded layout was removed

`Project.save(layout="sharded")` wrote `shards/*.yaml` but `Project.open` never read them: an edited
shard had no effect, a removed key stayed in `read_shards()`, and the manifest kept a full copy of
the data. SDD-003 gets TOOL-PRJ-060 from file granularity instead. Owner decision, 2026-12-11.

A project saved with the old layout still opens: its manifest is complete. A leftover `shards/`
directory is ignored and can be deleted.

## Requirement → implementation → test evidence

| Requirement | Implementation | Test evidence |
|---|---|---|
| TOOL-PRJ-060 | one `.tests` file per unit; id order in `ectt.tcm.datacases.dump_test_cases_document` | `tests/prj/test_concurrent_edit_merge.py` (real `git merge`) |
| TOOL-PRJ-030 | schema dispatch and migration reporting | `tests/prj/test_schema_dispatch.py`, `tests/prj/test_migration.py` |

## Limits

- Two cases added at the same sort position still give a line-level conflict.
- Two edits to neighbouring keys of `ectt.project` can conflict; the file is small and the
  conflict is local.
- Only `.tests` files are exercised by the merge tests. Scope and environment files get
  locality from being separate files.

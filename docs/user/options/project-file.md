<!--
SPDX-License-Identifier: Apache-2.0
-->

# DRAFT: Project file settings

> **Status: DRAFT** - authored for WP-CORE-07. This page describes only what
> exists in the code today; anything planned is marked **not yet available**.
> The final wording is the owner's decision.

A project is a directory with an `./ectt.project` file at its root
(`ectt.prj.project.Project`). The file is restricted YAML: every scalar is a
string, and the tool refuses to overwrite comments unless told to.

| key | meaning |
|---|---|
| `schema_version` | format version; `1` today. Newer versions are refused by name |
| `name` | project name (default: the directory name) |
| `source_roots` | project-relative folders holding user source. The tool never writes there |
| `output_root` | project-relative folder for generated output; may be empty |
| `settings` | a mapping kept with the project; no key in it is interpreted yet |
| `coverage_thresholds` | optional, see below |

Paths must stay inside the project: absolute paths and `..` are refused.

## Coverage thresholds

Read by `ectt.prj.thresholds.coverage_thresholds_from_data`.

| key | meaning |
|---|---|
| `metrics` | at least one of `statements`, `branches`, `mcdc`, each an exact fraction such as `4/5`. Decimals are refused |
| `allow_not_applicable` | list of metrics that may be absent without failing |

A command-line option that enforces these thresholds is **not yet available**.

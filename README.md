# Embedded C Unit Test Tool

An open-source unit and integration testing tool for embedded C software —
a functional alternative to VectorCAST/C++, Cantata, LDRA TBrun/LDRAunit, and
Tessy.

[![Traceability](https://github.com/suduli/embedded-c-unit-test-tool/actions/workflows/traceability.yml/badge.svg)](https://github.com/suduli/embedded-c-unit-test-tool/actions/workflows/traceability.yml)
[![License: Apache 2.0](https://img.shields.io/badge/License-Apache%202.0-blue.svg)](LICENSE)
[![Status](https://img.shields.io/badge/status-early%20implementation-orange)](#project-status)

**Early implementation, not released.** From the command line the tool
analyses a C project, generates a test harness and stubs, builds and runs the
tests on the host with GCC, measures coverage and writes reports. A desktop
window (PySide6) covers part of the same workflow. Target execution has not
been run on a real simulator or debug probe. See
[Project status](#project-status).

## Try it

Python 3.11 or newer. From a checkout:

```sh
python -m pip install -e ".[dev]"
python -m ectt.cli --help
```

[`docs/user/installation.md`](docs/user/installation.md) and
[`docs/user/commands.md`](docs/user/commands.md) describe what each command
does today. To work on the code, read the
[developer guide](docs/developer-guide.md).

## What the tool does

The tool supports the full dynamic testing workflow for C source code:

- **Project ingestion** — pull in a C codebase and its build configuration
- **Interface analysis** — parse with a production C front-end and derive an
  analysis model (no repair of non-building code; the project must already
  compile)
- **Test harness and stub generation** — synthesize the scaffolding a unit
  test needs
- **Automatic and manual test case authoring** — derive cases automatically
  and let engineers write their own against the same model
- **Execution on host and embedded targets** — run the same test case both
  ways
- **Structural coverage up to MC/DC** — measured, not instrumented; coverage
  instrumentation comes from the user's own compiler (gcov/llvm-cov)
- **Requirements traceability** — link requirements to test cases to code
  locations, and check that link, not just record it
- **Certification-oriented reporting** — evidence suitable for ISO 26262,
  IEC 61508, IEC 62304, EN 50128, DO-178C

**Out of scope for v1.0:** C++ support, Ada support, system-level/HIL test
orchestration, static analysis as a primary feature (integration only),
formal verification.

**Intended users:** embedded software engineers doing unit/integration
testing, verification engineers producing certification evidence,
quality/safety managers reviewing coverage and traceability, and CI/CD
engineers automating verification pipelines.

Full detail: [`SRS-001-requirements.md`](SRS-001-requirements.md) — 323
numbered requirements with priority, phase, and verification method.

## Architecture at a glance

24 components across 7 layers, 69 dependency edges, 239 design elements — all
allocated from the 321 in-scope requirements above, and validated by a
checker that fails the build if any requirement goes unallocated or any
diagram disagrees with the design it depicts.

| Layer | Name | Role |
|---|---|---|
| L0 | Platform and Persistence | Determinism, error handling, project storage — everything else depends on it |
| L1 | Comprehension | Reads user code and build configuration, produces the analysis model |
| L2 | Synthesis | Test case derivation and generation, consuming models only |
| L3 | Realization | Build orchestration and execution, on host and on target |
| L4 | Evidence | Coverage, change impact, reporting, traceability |
| L5 | Interfaces | The CLI and desktop front-ends, both on one published engine API |
| L6 | Assurance and Ecosystem | AI assist, migration, packaging, qualification, extension, security |

Explore it interactively:
**[suduli.github.io/embedded-c-unit-test-tool](https://suduli.github.io/embedded-c-unit-test-tool/)**
— a layer map, eight per-layer component views, a full component index with
every id spelled out, and a diagram of how the design documents connect to
one another. Each view is a self-contained page: pan, zoom, search, trace a
relationship, switch theme, export.

## Documentation map

| Document | Content |
|---|---|
| [`SRS-001-requirements.md`](SRS-001-requirements.md) | What the tool must do — 323 requirements, priority, phase, verification method |
| [`ADR-001-architecture-decisions.md`](ADR-001-architecture-decisions.md) | The open decisions: core language, front-end technology, qualification scope |
| [`design/SDD-001-architecture.md`](design/SDD-001-architecture.md) | The seven-layer structure, all 24 components, principal flows, cross-cutting rules |
| [`design/SDD-002-interfaces.md`](design/SDD-002-interfaces.md) | The seven load-bearing seams: analysis model, test case model, coverage model, engine API, extension points |
| [`design/SDD-003-data-model.md`](design/SDD-003-data-model.md) | What is written to disk: project/output tree, file granularity, diff stability, schema migration |
| [`design/SDD-004-traceability-architecture.md`](design/SDD-004-traceability-architecture.md) | The trace meta-model, id rules, the checker, and the CI gate |
| [`design/trace/design-elements.yaml`](design/trace/design-elements.yaml) | **The authoritative register.** Where every document disagrees with this file, the document is defective |
| [`design/README.md`](design/README.md) | Full index of the design documentation, the trace artifacts, and how the diagrams are generated and checked |
| [`PLAN-001-specification-analysis-and-work-breakdown.md`](PLAN-001-specification-analysis-and-work-breakdown.md) | Specification analysis, the 180-package work breakdown with critical path, and the specification-based test design for all 323 requirements |

Every document above links to the others and to the published site — start
at any one of them and you can reach the rest.

## Why the design is machine-checked

A specification this size (323 requirements, 24 components) drifts from its
own design documents the moment someone edits one without the other. Instead
of relying on review discipline, `design/trace/design-elements.yaml` is the
single authoritative allocation of every requirement to a design element, and
[`design/trace/trace_check.py`](design/trace/trace_check.py) validates it —
run on every push:

```sh
python3 design/trace/trace_check.py --check-diagrams design/diagrams
```

It fails the build on an unallocated requirement, a reference to one that
doesn't exist, an upward layer dependency, a cycle in the component graph, or
a diagram that draws a component or an edge the register doesn't have. The
architecture diagrams are hand-authored for the editorial judgement that
requires — which twelve components share a legible page, what an edge means
in words — but the checker keeps them from silently drifting from the design
they claim to depict. See [`design/README.md`](design/README.md) for the
full rationale.

## Project status

**Early implementation, not released.** What works today:

| Area | State | Details |
|---|---|---|
| Analysis, harness and stub generation | Command line | [commands](docs/user/commands.md), [generation](docs/user/generation.md) |
| Build and run | Host, GCC | [`build-run`](docs/user/commands.md#build-run) |
| Coverage, including MC/DC with GCC | Command line; the window shows line coverage only | [coverage](docs/user/coverage.md), [MC/DC](docs/user/mcdc.md) |
| Reports | HTML coverage report from `coverage-run --html` | [`coverage-run`](docs/user/commands.md#coverage-run) |
| Desktop window | Projects, scopes, test tree and runs, test case table, results, coverage, build, console | [GUI](docs/user/gui.md) |
| Target execution (simulator, probe) | Plans composed and tested; not run on real hardware | [verification notes](docs/verification/) |
| AI assistance, packaging and installer | Not started | |

The window does not yet generate reports or stubs itself. Limits of each work
package are recorded in [`docs/verification/`](docs/verification/). Live status
is on [GitHub Project #5](https://github.com/users/suduli/projects/5).

## License

[Apache License 2.0](LICENSE) (Apache-2.0). See
[LICENSEES](LICENSEES) for a plain-language summary: use, modify and distribute
freely, keep the notices, and contributors grant a patent licence.

### Generated files

The parts of generated files that come from ECTT are licensed under
[MIT-0](LICENSES/MIT-0.txt). ECTT claims no rights over your code or your test data.

## Contributing

Work is tracked as GitHub issues. The [developer guide](docs/developer-guide.md)
lists the checks every change must pass.

# Design documentation

Design for the tool specified by [`SRS-001-requirements.md`](../SRS-001-requirements.md),
structured so that every requirement's allocation to a design element is
machine-checked rather than asserted in prose.


<!-- nav:start -->
**Related documents** — [SRS-001](../SRS-001-requirements.md) · [ADR-001](../ADR-001-architecture-decisions.md) · [ADR-006](../ADR-006-fork-or-build-fresh.md) · [SDD-001](SDD-001-architecture.md) · [SDD-002](SDD-002-interfaces.md) · [SDD-003](SDD-003-data-model.md) · [SDD-004](SDD-004-traceability-architecture.md) · [SDD-005](SDD-005-external-integration.md) · [Register](trace/design-elements.yaml) · **Design index** *(you are here)*

Architecture diagrams: [specifications](diagrams) · published at [the documentation site](https://suduli.github.io/embedded-c-unit-test-tool/), which spells out every component id in full and shows how these documents connect.
<!-- nav:end -->

## Documents

| Document | Content |
|---|---|
| [`SDD-001-architecture.md`](SDD-001-architecture.md) | Architectural drivers, seven-layer structure, 24 components, principal flows, cross-cutting rules, open decisions |
| [`diagrams/`](diagrams/) | **Authored.** Nine Archify specifications — a layer map and eight per-layer component views — rendered to interactive HTML in [`../docs/diagrams/`](../docs/diagrams/) |
| [`SDD-002-interfaces.md`](SDD-002-interfaces.md) | The seven load-bearing seams (five of them published) and the one internal port: analysis model, test case model, result set, coverage model, report model, engine API, extension points |
| [`SDD-003-data-model.md`](SDD-003-data-model.md) | What is written to disk: the project/output tree split, file granularity, diff stability, schema migration, archival records |
| [`SDD-004-traceability-architecture.md`](SDD-004-traceability-architecture.md) | The trace meta-model, id rules, link types, checker, CI gate, and extension to code and tests |
| [`SDD-005-external-integration.md`](SDD-005-external-integration.md) | The third-party projects the tool orchestrates — frameworks, front-end, coverage, target execution, supply chain — with version floors, and the linked-vs-subprocess licence rule |
| [`ATG-cbmc-adapter-proposal.md`](ATG-cbmc-adapter-proposal.md) | **Proposed, not approved.** How automatic test generation would use CBMC (ADR-003) |
| [`oss-integration.archify.json`](oss-integration.archify.json) | **Authored, unchecked.** The integration dependency map. Sits beside [`doc-map.archify.json`](doc-map.archify.json) rather than in [`diagrams/`](diagrams/) because it draws third-party projects, which are deliberately not register components — see SDD-005 §9 |

## Trace artifacts

| File | Form | Edit? |
|---|---|---|
| [`trace/design-elements.yaml`](trace/design-elements.yaml) | **Authoritative** register: 24 components, 239 design elements, requirement allocation | Yes — this is the source |
| [`trace/trace_check.py`](trace/trace_check.py) | Validator and matrix generator | Yes |
| [`trace/requirement-matrix.csv`](trace/requirement-matrix.csv) | Per-requirement view: priority, phase, verification, components, elements | No — generated |
| [`trace/trace-graph.json`](trace/trace-graph.json) | Full graph, both directions | No — generated |
| [`diagrams/*.archify.json`](diagrams/) | Architecture diagram specifications | Yes — authored, and checked against the register |
| [`../docs/diagrams/*.html`](../docs/diagrams/) | Rendered interactive diagrams | No — produced by `archify deliver` |
| [`../docs/components.html`](../docs/components.html) | Component index — every id spelled out in full | No — generated |
| [`../docs/index.html`](../docs/index.html) | Documentation hub linking every document and view | No — generated |

**The register is authoritative; the SDD documents render it.** Where they
disagree, the SDD is defective. See SDD-004 §3 for why it is arranged that way.

## Checking

```sh
python3 design/trace/trace_check.py
```

```
Requirement allocation
  SRS requirements            323
  out of v1.0 scope (F)       2
  in scope                    321
  allocated                   321
  UNALLOCATED                 0
  design elements             239
  derived (no requirement)    2
  components                  24
```

followed by per-priority, per-phase and per-category tables, then:

```
OK: every in-scope requirement is allocated and the design graph is well formed
```

Fourteen classes of error, all fatal — see SDD-004 §4. In summary: an
unallocated requirement, a reference to a requirement that does not exist, a
requirement line the parser could not read (an unparsed requirement would be an
unchecked one), a parsed count that disagrees with the register's declared
count, a duplicate or malformed id, a field of the wrong shape, an unjustified
derived element, a verification method that does not cover what the element
allocates, a `refines` cycle, an unpermitted upward layer dependency, or a cycle
in the component graph.

Exit `0` clean, `1` findings, `2` could not run. Findings go to stderr, the
summary to stdout. **A run that finds errors writes no artifacts** — the script
does not get to break the fail-safe rule it exists to enforce. Requires PyYAML.

Regenerate the derived artifacts after changing the register:

```sh
python3 design/trace/trace_check.py \
  --check-diagrams  design/diagrams \
  --emit-matrix     design/trace/requirement-matrix.csv \
  --emit-json       design/trace/trace-graph.json \
  --emit-components docs/components.html \
  --emit-index      docs/index.html
```

## Diagrams

The architecture diagrams are **authored, not generated**, which is a departure
from how everything else here is produced. A generator cannot choose which
components belong on a page together, what an edge means in words, or where the
seam between two layers is worth showing; those are editorial judgements, and a
mechanically-emitted picture of a 69-edge graph is one nobody reads.

Authoring them by hand would ordinarily make them a second source of truth that
goes stale silently — exactly the failure this directory exists to prevent. So
the freedom is bounded: the diagrams choose *how* to say things, and the checker
enforces *what* they may say.

```sh
python3 design/trace/trace_check.py --check-diagrams design/diagrams
```

That fails when a diagram draws a component or an edge the register does not
have, when it omits an edge belonging to a component it owns, or when any
component is owned by no diagram or by more than one. A node's `tag` declares
ownership: a bare layer id means the diagram is answerable for that component's
edges, and a tag ending in `context` means the node is shown only as a
dependency target. The eight component views own all 24 components exactly once.

Rebuild the HTML after editing a specification. This needs Node and the
[archify](https://github.com/tt-a1i/archify) skill (`npx skills add tt-a1i/archify -g`):

```sh
node "$ARCHIFY/bin/archify.mjs" deliver architecture \
  design/diagrams/<name>.archify.json \
  docs/diagrams/<name>.html --quality showcase
```

`layer-map` is the one exception: it is delivered without `--quality showcase`.
Its eighteen aggregated edges over seven layers contain a K5, so no layout can
draw it without crossings and the showcase profile can never pass. It is a
deliberately dense map and is rendered as one.

## Reading the design

`docs/` is a small published site, served by GitHub Pages from this repository:

| Page | What it gives you |
|---|---|
| [`docs/index.html`](../docs/index.html) | The hub. Every document, every diagram, and for each view the components it owns — with their full names, not just their ids. |
| [`docs/components.html`](../docs/components.html) | All 24 components spelled out: responsibility, dependencies in both directions, element count, and the view that draws each. |
| [`docs/doc-map.html`](../docs/doc-map.html) | One picture of how the documents relate: what states the requirements, where they are allocated, what checks that, and what you read. |

The hub and the component index are **generated**, for the same reason the
matrix is. Both name components, and a component's full name is register data;
a page that spelled those out in hand-written HTML would be a second source of
truth for the one thing this directory exists to keep single. The one-line
description under each diagram on the hub is read from that diagram's own first
card, so the hub and the artifact it describes cannot disagree either. Both are
covered by the determinism gate.

The document map is a hand-authored Archify diagram
([`doc-map.archify.json`](doc-map.archify.json)). It sits outside
`design/diagrams/` because it draws documents rather than components, so the
register check does not apply to it.

The rendered diagram artifacts are committed and published with GitHub Pages. They do
not render inline on GitHub the way the previous Mermaid diagrams did — that is
the cost of the trade; the specifications stay readable in a diff, and the
published pages are explorable rather than static.


## Status

Draft, tracking SRS-001 v0.1, which is not baselined.

**ADR-001** (implementation language: Python; GUI: PySide6; qualification
scope: Tier 1 discipline in v1.0) and **ADR-006** (build fresh, do not fork
UTBotCpp) are both **Accepted** — the one genuine blocker SDD-001 §8 named is
now cleared. Project file syntax, symbolic execution engine, coverage backend
strategy, license, and packaging mechanism remain open as ADR-002 through
ADR-005 and ADR-007; none of those is recorded yet. Elements whose shape
depends on one of those still-open decisions carry an `open:` field naming it;
SDD-001 §8 tabulates how each outcome is absorbed.

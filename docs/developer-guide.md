# Developer guide

## Setup

Python 3.11 or newer; CI uses 3.11.

```sh
python -m venv .venv
```

Activate it (`.venv\Scripts\activate` on Windows, `source .venv/bin/activate`
elsewhere), then:

```sh
python -m pip install -e ".[dev]"
```

Some tests also use `gcc`, `gdb` or cross compilers, and skip when they are not
on `PATH`.

## The gates

Every change must pass these before it is committed; CI runs them on Linux and
Windows.

```sh
python -m pytest -q -p no:cacheprovider
python -m ruff check src tests
python -m mypy src
python design/trace/plan_check.py
python design/trace/trace_check.py
```

CI also requires at least 80 % line coverage
(`--cov=ectt --cov-report=term --cov-fail-under=80`).

If you change the requirements, the design register or the diagrams, regenerate
the committed trace artifacts; CI requires them byte-identical:

```sh
python design/trace/trace_check.py --check-diagrams design/diagrams --emit-matrix design/trace/requirement-matrix.csv --emit-json design/trace/trace-graph.json --emit-components docs/components.html --emit-index docs/index.html
```

## Layout

| Path | Content |
|---|---|
| `src/ectt/` | one sub-package per component (`core`, `ana`, `gen`, `cov`, ...) |
| `tests/` | the same split, plus `tests/e2e/` |
| `design/` | design documents, the element register and the trace checkers |
| `docs/user/` | user documentation (draft) |
| `docs/verification/` | one analysis note per work package: evidence and limits |
| `tools/` | repository tooling |
| `spikes/` | validation spikes; not product code |

A component may import only what the layering in
[`design/SDD-001-architecture.md`](../design/SDD-001-architecture.md) allows;
tests enforce some of these boundaries.

## Adding a command

Add the operation to `src/ectt/api/catalogue.py`, its messages to
`src/ectt/core/text.py`, a handler module in `src/ectt/cli/` registered in
`cli/dispatch.py`, and a section in `docs/user/commands.md` (a test requires
it).

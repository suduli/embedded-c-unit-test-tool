"""The Tree tab without Qt: load the tree, filter it, and plan what running a node means.

Loading and reporting are the ``project-tree`` operation; running is ``generate-harness`` and
``build-run`` (TOOL-UIX-010). Filtering uses the same function as the command's filter options,
on the tree already loaded, so typing does not rescan the project.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ectt.cli.generate_harness import STUB_RECORD
from ectt.core.errors import EcttError
from ectt.core.text import message as text_for
from ectt.gen.harness import STATIC_EXPOSURE_INCLUDE_MARKER
from ectt.gui.engine import EngineResult, call
from ectt.gui.errors import explain_fields
from ectt.rep.tree import OUTCOMES, Node, find_node, unit_key
from ectt.tcm.datacases import DataDrivenTestCase, load_test_cases_file

__all__ = [
    "RunUnit",
    "Tree",
    "build_tree",
    "can_build_anyway",
    "load_commands",
    "load_tree",
    "plan_runs",
    "report_text",
]


@dataclass(frozen=True)
class Tree:
    """A loaded project tree and where the project keeps its output."""

    root: str
    analysis: str
    node: Node
    problems: tuple[str, ...]
    output: Path
    #: Environments ``build-run`` can execute: host target, GCC.
    runnable: frozenset[str] = field(default_factory=frozenset)
    coverage_enabled: frozenset[str] = field(default_factory=frozenset)
    sanitize_enabled: frozenset[str] = field(default_factory=frozenset)


def _node(data: dict[str, Any]) -> Node:
    coverage = data["coverage"] or {"covered": 0, "total": 0}
    plain = {
        k: data[k]
        for k in ("id", "kind", "name", "environment", "unit", "test_id", "file", "line", "outcome", "stale",
                  "source_file", "source_line")
    }
    metrics = data.get("coverage_metrics", {})
    branches = metrics.get("branches") or {"covered": 0, "total": 0}
    functions = metrics.get("functions") or {"covered": 0, "total": 0}
    return Node(
        **plain,
        branch_covered=branches["covered"], branch_total=branches["total"],
        function_covered=functions["covered"], function_total=functions["total"],
        counts=dict(data["counts"]),
        covered=coverage["covered"],
        total=coverage["total"],
        notes=list(data["notes"]),
        failures=list(data["failures"]),
        children=[_node(child) for child in data["children"]],
    )


def _tree_argv(root: str, analysis: str) -> list[str]:
    return ["project-tree", "--root", root, *(["--analysis", analysis] if analysis else [])]


def load_commands(root: str, analysis: str = "") -> list[list[str]]:
    """The commands whose answers make the tree."""
    return [_tree_argv(root, analysis), ["project-show", "--root", root], ["environment-list", "--root", root]]


def load_tree(root: str, analysis: str = "") -> tuple[Tree | None, str]:
    """``(tree, "")``, or ``(None, why)`` when the engine refuses."""
    results: list[EngineResult] = []
    for argv in load_commands(root, analysis):
        results.append(call(argv))
        if not results[-1].ok:
            break
    return build_tree(analysis, results)


def build_tree(analysis: str, results: Sequence[EngineResult]) -> tuple[Tree | None, str]:
    """The tree from the answers to ``load_commands``, or the first refusal."""
    refused = next((result for result in results if not result.ok or not result.data), None)
    if refused is not None or len(results) != 3:
        return None, refused.error if refused is not None else ""
    listed, shown, environments = results
    runnable = frozenset(
        entry["name"]
        for entry in environments.data["environments"]
        if (env := entry.get("environment")) and env["target"] == "host" and env["toolchain"] == "gcc"
    )
    output = Path(shown.data["root"]) / (shown.data["output_root"] or "build/ectt")
    return Tree(
        root=shown.data["root"],
        analysis=analysis,
        node=_node(listed.data["tree"]),
        problems=tuple(listed.data["problems"]),
        output=output,
        runnable=runnable,
        coverage_enabled=frozenset(
            entry["name"] for entry in environments.data["environments"]
            if entry["name"] in runnable and entry["environment"]["coverage"] != "none"
        ),
        sanitize_enabled=frozenset(
            entry["name"] for entry in environments.data["environments"]
            if entry["name"] in runnable and entry["environment"]["sanitize"]
        ),
    ), ""


def report_text(tree: Tree, node_id: str) -> tuple[str, str]:
    """``(JSON report of one node, "")``, or ``("", why)``."""
    result = call([*_tree_argv(tree.root, tree.analysis), "--node", node_id])
    if not result.ok:
        return "", result.error
    return json.dumps(result.data, sort_keys=True, indent=1) + "\n", ""


@dataclass(frozen=True)
class RunUnit:
    """One unit of one environment to build and run."""

    environment: str
    unit: str
    test_files: tuple[str, ...]
    select: tuple[str, ...]  # empty: every test of the unit
    expected: int = 0  # how many tests the tree knows this run has
    make_stubs: bool = False  # the user asked for stubs to be generated for this unit

    def _harness_dir(self, tree: Tree) -> Path:
        return tree.output / self.environment / "generated" / unit_key(self.unit) / Path(self.unit).stem

    def missing_stubs(self, tree: Tree) -> tuple[str, ...]:
        """External callees of a unit whose stubs were neither generated nor written by hand (#497)."""
        harness = self._harness_dir(tree)
        if not tree.analysis or (harness / STUB_RECORD).is_file() or (harness / "stubs.c").is_file():
            return ()
        preview = call(["scope-preview", "--analysis", tree.analysis, "--members", json.dumps([self.unit])])
        return tuple(c["symbol"] for c in preview.data["external"]) if preview.ok and preview.data else ()

    def commands(self, tree: Tree, cflags: str = "") -> tuple[list[list[str]], str]:
        """``(ectt argument lists, "")`` in order, or ``([], why)``.

        With an analysis file the harness is generated again, with the stubs it was last generated
        with. A harness whose stubs were not recorded is left as it is.
        """
        if len(self.test_files) > 1:
            return [], text_for("gui.tree.many_test_files", unit=self.unit, files=", ".join(self.test_files))
        cases: list[str] = []
        stubbed: tuple[DataDrivenTestCase, ...] = ()
        if self.test_files:
            path = Path(tree.root) / self.test_files[0]
            try:
                loaded = load_test_cases_file(path).cases
            except (EcttError, OSError, ValueError) as exc:
                why = explain_fields(exc.to_dict()) if isinstance(exc, EcttError) else str(exc)
                return [], f"{self.test_files[0]}: {why}"
            if any(case.unit != self.unit for case in loaded):
                return [], text_for("gui.tree.shared_test_file", unit=self.unit, file=self.test_files[0])
            stubbed = tuple(case for case in loaded if case.stubs or case.expected.call_order)
            cases = ["--test-cases", str(path)]
        key = unit_key(self.unit)
        base = tree.output / self.environment
        harness = self._harness_dir(tree)
        generated = harness.parent
        unrecorded = not (harness / STUB_RECORD).is_file()
        hand_made_stubs = unrecorded and (harness / "stubs.c").is_file()
        if stubbed and unrecorded and not hand_made_stubs and not self.make_stubs:
            return [], text_for("gui.tree.stubs_needed", unit=self.unit, path=str(generated))
        commands: list[list[str]] = []
        if tree.analysis and not hand_made_stubs:
            commands.append(
                ["generate-harness", "--analysis", tree.analysis, "--unit", self.unit,
                 "--output", str(generated), *cases, *(["--stubs", "auto"] if self.make_stubs else ["--reuse-stubs"]),
                 *_exposure(harness)]
            )
        elif not (harness / "harness.c").is_file():
            return [], text_for("gui.tree.no_harness", unit=self.unit)
        results = base / "results" / key
        select: list[str] = []
        if self.select:
            chosen = json.dumps(list(self.select))
            results /= "select-" + hashlib.sha256(chosen.encode("utf-8")).hexdigest()[:8]
            select = ["--select", chosen]
        build = ["build-run", "--root", tree.root, "--unit", self.unit, "--harness", str(harness),
                 "--output", str(results), *cases, *select]
        if self.environment in tree.coverage_enabled:
            build.append("--coverage")
        if self.environment in tree.sanitize_enabled:
            build += ["--sanitize", "address,undefined"]
        if cflags.strip():
            build += ["--cflags", cflags.strip()]
        commands.append(build)
        return commands, ""

    def debug_commands(self, tree: Tree, cflags: str = "") -> tuple[list[list[str]], str]:
        """As ``commands`` for the one selected test, ending in ``debug-prepare`` in place of ``build-run``."""
        commands, refusal = self.commands(tree, cflags)
        if refusal:
            return [], refusal
        build = commands[-1]
        (test,) = self.select
        kept = [part for option in ("--root", "--unit", "--harness", "--test-cases", "--cflags") if option in build
                for part in (option, build[build.index(option) + 1])]
        # Beside the unit's results folder, not in it: ``build-run`` refuses to take over a folder
        # that it did not make and that holds something.
        name = f"debug-{unit_key(self.unit)}-{hashlib.sha256(test.encode('utf-8')).hexdigest()[:8]}"
        folder = tree.output / self.environment / "results" / name
        return [*commands[:-1], ["debug-prepare", *kept, "--output", str(folder), "--test", test]], ""


def _exposure(harness: Path) -> list[str]:
    """``--expose-statics`` when the existing harness was generated with it."""
    try:
        text = (harness / "harness.c").read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return []
    return ["--expose-statics"] if STATIC_EXPOSURE_INCLUDE_MARKER in text else []


def can_build_anyway(build: list[str]) -> bool:
    """After a refused ``generate-harness``: is there a harness for ``build-run`` or ``debug-prepare``?

    It is safe to use: both refuse a harness whose cases are out of date.
    """
    if not build or build[0] not in ("build-run", "debug-prepare"):
        return False
    return (Path(build[build.index("--harness") + 1]) / "harness.c").is_file()


def _units_under(tree: Tree, node: Node) -> list[Node]:
    return [
        unit
        for unit in tree.node.walk()
        if unit.kind == "unit"
        and (
            unit.environment == node.environment and unit.unit == node.unit
            if node.unit
            else node.kind == "project" or unit.environment == node.environment
        )
    ]


def plan_runs(tree: Tree, node_ids: str | Sequence[str]) -> tuple[list[RunUnit], str]:
    """What running the selected nodes means, or why they cannot be run.

    A project, environment or unit selects every test of its units; a function or a test case only
    its own tests. Each test runs once, however many selected nodes hold it.
    """
    ids = [node_ids] if isinstance(node_ids, str) else list(node_ids)
    nodes = [node for i in ids if (node := find_node(tree.node, i)) is not None]
    if not nodes:
        return [], text_for("gui.tree.nothing_selected")
    wanted: dict[tuple[str, str], set[str] | None] = {}  # None: the whole unit
    for node in nodes:
        narrowed = node.kind in ("function", "case")
        tests = {n.test_id for n in node.walk() if n.kind == "case"}
        for unit in _units_under(tree, node):
            key = (unit.environment, unit.unit)
            if not narrowed:
                wanted[key] = None
            elif tests and (chosen := wanted.get(key, set())) is not None:
                wanted[key] = chosen | tests
    skipped = sorted({environment for environment, _unit in wanted} - tree.runnable)
    runs: list[RunUnit] = []
    for unit in (n for n in tree.node.walk() if n.kind == "unit"):
        key = (unit.environment, unit.unit)
        if key not in wanted or unit.environment not in tree.runnable:
            continue
        cases = [n for n in unit.walk() if n.kind == "case"]
        files = {n.file for n in cases if n.file != unit.unit}
        chosen = wanted[key]
        runs.append(
            RunUnit(
                unit.environment,
                unit.unit,
                tuple(sorted(files)),
                tuple(sorted(chosen or ())),
                len({n.test_id for n in cases}) if chosen is None else len(chosen),
            )
        )
    why = text_for("gui.tree.not_runnable", names=", ".join(skipped)) if skipped else ""
    if not runs:
        return [], why or text_for("gui.tree.no_tests")
    return runs, why


def status_choices() -> tuple[str, ...]:
    return ("", *OUTCOMES, "stale", "untested")

"""Project and environment management without Qt (DSN-GUI-020, -030, -050).

Every action is one engine operation. The Qt tab (``ectt.gui.projectpanel``) only collects values and
shows what comes back, so each rule here is tested without a display.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass, field

from ectt.gui.engine import EngineResult, call
from ectt.prj.environments import (
    ENVIRONMENT_COVERAGE,
    ENVIRONMENT_FRAMEWORKS,
    ENVIRONMENT_TARGETS,
    ENVIRONMENT_TOOLCHAINS,
)

__all__ = ["CHOICES", "EnvironmentForm", "ProjectSession"]

#: The values each dropdown offers, taken from the engine's own vocabulary.
CHOICES = {
    "toolchain": ENVIRONMENT_TOOLCHAINS,
    "target": ENVIRONMENT_TARGETS,
    "coverage": ENVIRONMENT_COVERAGE,
    "framework": ENVIRONMENT_FRAMEWORKS,
}


@dataclass
class EnvironmentForm:
    """What the environment dialog collects (TOOL-UIX-070); sources one per line, or a scope."""

    name: str = ""
    toolchain: str = "gcc"
    target: str = "host"
    coverage: str = "none"
    framework: str = "unity"
    scope: str = ""
    sources_text: str = ""
    sanitize: bool = False

    def sources(self) -> list[str]:
        return [line.strip() for line in self.sources_text.splitlines() if line.strip()]

    def argv(self, root: str) -> list[str]:
        argv = ["--root", root, "--name", self.name.strip(), "--toolchain", self.toolchain,
                "--target", self.target, "--framework", self.framework, "--coverage", self.coverage]
        if self.scope.strip():
            argv += ["--scope", self.scope.strip()]
        if self.sources():
            argv += ["--sources", json.dumps(self.sources())]
        if self.sanitize:
            argv.append("--sanitize")
        return argv

    @classmethod
    def from_environment(cls, data: dict[str, object]) -> EnvironmentForm:
        sources = data.get("sources") or []
        return cls(
            name=str(data["name"]), toolchain=str(data["toolchain"]), target=str(data["target"]),
            coverage=str(data["coverage"]), framework=str(data["framework"]), scope=str(data.get("scope") or ""),
            sanitize=bool(data.get("sanitize")),
            sources_text="\n".join(str(s) for s in sources) if isinstance(sources, list) else "",
        )


@dataclass
class ProjectSession:
    """An open (or no) project and the environments ticked for a run."""

    root: str = ""
    name: str = ""
    source_roots: list[str] = field(default_factory=list)
    ticked: set[str] = field(default_factory=set)

    @property
    def is_open(self) -> bool:
        return bool(self.root)

    def create(self, root: str, name: str = "", source_roots: Sequence[str] = ()) -> EngineResult:
        argv = ["project-create", "--root", root]
        if name:
            argv += ["--name", name]
        if source_roots:
            argv += ["--source-roots", json.dumps(list(source_roots))]
        return self._adopt(call(argv))

    def open(self, root: str) -> EngineResult:
        return self._adopt(call(["project-show", "--root", root]))

    def close(self) -> None:
        self.root, self.name, self.source_roots, self.ticked = "", "", [], set()

    def _adopt(self, result: EngineResult) -> EngineResult:
        if result.ok and isinstance(result.data, dict):
            self.root = str(result.data["root"])
            self.name = str(result.data["name"])
            self.source_roots = list(result.data["source_roots"])
            self.ticked = set()
        return result

    def environments(self) -> list[dict[str, object]]:
        """Every environment file as the engine lists it; an unusable one carries its problem."""
        result = call(["environment-list", "--root", self.root])
        return list(result.data["environments"]) if result.ok and result.data else []

    def save(self, form: EnvironmentForm, *, existing: bool) -> EngineResult:
        return call(["environment-update" if existing else "environment-create", *form.argv(self.root)])

    def delete(self, name: str) -> EngineResult:
        self.ticked.discard(name)
        return call(["environment-delete", "--root", self.root, "--name", name])

    def tick(self, name: str, on: bool) -> None:
        (self.ticked.add if on else self.ticked.discard)(name)

    def check_selection(self) -> EngineResult:
        """The engine's verdict on the ticked environments: all usable, or every problem named (UIX-100)."""
        return call(["environment-list", "--root", self.root, "--names", json.dumps(sorted(self.ticked))])

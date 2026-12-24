"""Score an AI provider on the fixture functions in ``tools/ai_fixtures`` (#507).

    python tools/ai_benchmark.py [--provider module:factory] [--allow-remote]

Each fixture's first line gives a baseline input that leaves lines uncovered. The
provider is asked for test cases that reach them; each case is built, run and
measured with gcc and gcov through the same gate the tool uses.

- build_rate: share of proposed cases whose inputs fit the compiled function
- coverage_gain: share of the baseline's uncovered lines that accepted cases reach
- rejection_rate: share of proposals, failed calls and unusable replies included, that
  were rejected

The default provider is the built-in fake, which proposes nothing usable: its
scores say nothing about any model. Without gcc nothing is measured.
"""

from __future__ import annotations

import argparse
import importlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Collection
from dataclasses import dataclass
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ectt.aif import (
    AiSettings,
    ProvenanceLog,
    fake_provider,
    open_session,
    propose_cases,
)
from ectt.atg import BuildOutcome, CoverageDelta, ExecutionOutcome
from ectt.core.determinism import SystemClock
from ectt.plg import AiProviderDescriptor, AiProviderRegistry

FIXTURES = Path(__file__).resolve().parent / "ai_fixtures"
_INTEGER = re.compile(r"-?(0|[1-9][0-9]{0,8})")
_TIMEOUT = 60


@dataclass(frozen=True)
class Fixture:
    name: str
    parameters: tuple[str, ...]
    baseline: tuple[str, ...]
    source: str


def load_fixtures() -> list[Fixture]:
    fixtures = []
    for path in sorted(FIXTURES.glob("*.c")):
        source = path.read_text(encoding="utf-8")
        baseline = re.match(r"/\* baseline: (.*) \*/", source)
        signature = re.search(rf"^int {path.stem}\((.*)\)$", source, re.MULTILINE)
        assert baseline and signature, path.name
        parameters = tuple(p.split()[-1] for p in signature[1].split(","))
        fixtures.append(Fixture(path.stem, parameters, tuple(baseline[1].split()), source))
    return fixtures


class GccPort:
    """Build, run and measure one fixture's cases (the ``TestValidationPort``)."""

    def __init__(self, fixture: Fixture, directory: Path) -> None:
        self.fixture = fixture
        self.directory = directory
        name, count = fixture.name, len(fixture.parameters)
        arguments = ", ".join(f"atoi(v[{i + 1}])" for i in range(count))
        (directory / f"{name}.c").write_text(fixture.source, encoding="utf-8", newline="\n")
        (directory / "driver.c").write_text(
            f'#include <stdio.h>\n#include <stdlib.h>\n#include "{name}.c"\n'
            "int main(int c, char **v)\n"
            f'{{\n    (void)c;\n    printf("%d\\n", {name}({arguments}));\n    return 0;\n}}\n',
            encoding="utf-8",
            newline="\n",
        )
        self._tool("gcc", "--coverage", "-O0", "-c", "driver.c", "-o", "driver.o")
        self._tool("gcc", "--coverage", "driver.o", "-o", "driver")
        _, lines = self._run(fixture.baseline)
        self.covered = {line for line, hit in lines.items() if hit}
        self.uncovered = set(lines) - self.covered
        self.total = len(lines)

    def _tool(self, *command: str) -> str:
        return subprocess.run(
            command, cwd=self.directory, check=True, capture_output=True, text=True, timeout=_TIMEOUT
        ).stdout

    def _run(self, values: Collection[str]) -> tuple[str, dict[str, bool]]:
        """Run once; return what was printed and which fixture lines were hit."""
        (self.directory / "driver.gcda").unlink(missing_ok=True)
        printed = self._tool(str(self.directory / "driver"), *values).strip()
        lines: dict[str, bool] = {}
        inside = False
        for row in self._tool("gcov", "-t", "driver.o").splitlines():
            count, number, text = [*row.split(":", 2), "", ""][:3]
            if number.strip() == "0" and text.startswith("Source:"):
                inside = Path(text.removeprefix("Source:")).name == f"{self.fixture.name}.c"
            elif inside and count.strip() != "-" and number.strip() != "0":
                lines[f"line:{int(number)}"] = not count.strip().startswith(("#", "="))
        return printed, lines

    def _values(self, candidate: Any) -> list[str] | None:
        """The arguments, or ``None``: provider text is never compiled or run as anything else."""
        given = candidate.inputs.parameters
        if set(given) != set(self.fixture.parameters):
            return None
        values = [given[name] for name in self.fixture.parameters]
        return values if all(_INTEGER.fullmatch(v) for v in values) else None

    def build(self, candidate: Any) -> BuildOutcome:
        return BuildOutcome(self._values(candidate) is not None)

    def execute(self, candidate: Any) -> ExecutionOutcome:
        values = self._values(candidate)
        assert values is not None
        try:
            printed, lines = self._run(values)
        except subprocess.TimeoutExpired:
            return ExecutionOutcome("timeout")
        except subprocess.CalledProcessError:
            return ExecutionOutcome("crash")
        self._last = {line for line, hit in lines.items() if hit}
        return ExecutionOutcome("completed", return_value=printed)

    def measure(self, candidate: Any) -> CoverageDelta:
        before = len(self.covered)
        newly = tuple(sorted(self._last - self.covered))
        self.covered |= self._last
        return CoverageDelta(before, len(self.covered), self.total, newly)


def _share(part: int, whole: int) -> float | None:
    return part / whole if whole else None


def run(
    provider: AiProviderDescriptor,
    *,
    allow_remote: bool = False,
    only: Collection[str] = (),
) -> dict[str, Any]:
    """Score ``provider``; every score is ``None`` when it could not be measured."""
    result: dict[str, Any] = {
        "provider": provider.provider_id,
        "status": "not measured",
        "models": [],
        "build_rate": None,
        "coverage_gain": None,
        "rejection_rate": None,
        "functions": [],
    }
    if shutil.which("gcc") is None or shutil.which("gcov") is None:
        result["reason"] = "gcc and gcov are needed"
        return result
    registry = AiProviderRegistry()
    registry.register(provider)
    settings = AiSettings(provider.provider_id, remote_enabled=allow_remote)

    def disclose(recipient: str, data: str) -> None:
        print(f"sending to {recipient}: {data}", file=sys.stderr)

    with tempfile.TemporaryDirectory(prefix="ectt-ai-benchmark-") as temporary:
        log = ProvenanceLog(Path(temporary) / "ai.jsonl", SystemClock())
        session = open_session(registry, settings, log=log, disclose=disclose)
        for fixture in load_fixtures():
            if only and fixture.name not in only:
                continue
            directory = Path(temporary) / fixture.name
            directory.mkdir()
            port = GccPort(fixture, directory)
            gap = set(port.uncovered)
            seen = len(log.records())
            propose_cases(
                session,
                log,
                unit=f"{fixture.name}.c",
                function=fixture.name,
                targets=gap,
                context=f"Parameters are integers named {', '.join(fixture.parameters)}; "
                f"line:N is a line of this file.\n{fixture.source}",
                port=port,
            )
            records = log.records()[seen:]
            checks = [r for r in records if r["type"] == "validation"]
            result["functions"].append(
                {
                    "function": fixture.name,
                    "uncovered_lines": len(gap),
                    "reached_lines": len(gap & port.covered),
                    "proposed": sum(bool(r["candidate_id"]) for r in checks),
                    "built": sum(
                        bool(r["candidate_id"]) and r["reason"] != "build_failed" for r in checks
                    ),
                    "accepted": sum(r["disposition"] == "accepted" for r in checks),
                    "rejected": sum(r["disposition"] == "rejected" for r in checks),
                    "failed_calls": sum(
                        r["type"] == "attempt" and r["status"] != "ok" for r in records
                    ),
                }
            )
        result["models"] = sorted(
            {f"{r['model_id']}@{r['model_version']}" for r in log.records() if "model_id" in r}
        )
    total = {
        key: sum(row[key] for row in result["functions"])
        for key in ("uncovered_lines", "reached_lines", "proposed", "built", "accepted", "rejected")
    }
    result.update(
        status="measured",
        build_rate=_share(total["built"], total["proposed"]),
        coverage_gain=_share(total["reached_lines"], total["uncovered_lines"]),
        rejection_rate=_share(total["rejected"], total["accepted"] + total["rejected"]),
    )
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Score an AI provider on the fixture functions.")
    parser.add_argument("--provider", help="module:factory returning an AiProviderDescriptor")
    parser.add_argument("--allow-remote", action="store_true", help="let a remote provider be used")
    args = parser.parse_args(argv)
    factory = fake_provider
    if args.provider:
        module, _, name = args.provider.partition(":")
        factory = getattr(importlib.import_module(module), name)
    print(json.dumps(run(factory(), allow_remote=args.allow_remote), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

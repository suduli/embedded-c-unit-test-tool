"""Report dangling and duplicate ids across the repository (TASK-020).

Complements ``design/trace/plan_check.py``: that checks the requirement and
work-package allocation, this checks that every id written anywhere is defined
somewhere. Exit status 1 when a reference is dangling, otherwise 0. Not part of CI.

    python tools/id_check.py [--root PATH]

Scanned: tracked ``.md``, ``.py``, ``.yaml`` and ``.yml`` files, except ``tests/``
(which invents ids on purpose), ``spikes/``, ``vcast-findings/``, ``aidlc/`` and
``.claude/``.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

REFERENCE = {
    "TOOL": re.compile(r"\bTOOL-[A-Z]{3}-\d{3}\b"),
    "DSN": re.compile(r"\bDSN-[A-Z]{3}-\d{3}\b"),
    "WP": re.compile(r"\bWP-[A-Z]{3,5}-\d{2}\b"),
    "T": re.compile(r"(?<![A-Za-z0-9-])T-\d{2}\b"),
    "NR": re.compile(r"\bNR-\d{2}\b"),
    "ADR": re.compile(r"\bADR-\d{3}\b"),
}
SKIPPED = ("tests/", "spikes/", "vcast-findings/", "aidlc/", ".claude/")
REVIEW = "docs/reviews/2026-11-07-subsystem-requirements-and-tasks.md"
#: kind -> (files that define it, pattern whose group 1 is the defined id)
DEFINITIONS = {
    "TOOL": (("SRS-001-requirements.md",), r"^\*\*(TOOL-[A-Z]{3}-\d{3})\*\*"),
    "DSN": (("design/trace/design-elements.yaml",), r"^\s*-?\s*id:\s*(DSN-[A-Z]{3}-\d{3})\b"),
    "WP": (("PLAN-001-specification-analysis-and-work-breakdown.md",), r"^\| `(WP-[A-Z]{3,5}-\d{2})` \|[^|\n]*\| CMP-"),
    "T": ((REVIEW,), r"^\| (T-\d{2}) \|"),
    "NR": ((REVIEW,), r"^\| (NR-\d{2}) \|"),
}
#: Spikes are named in PLAN-001 section 4.4, not in the section 5.5 register.
SPIKES = {"WP-SPIKE-01", "WP-SPIKE-02", "WP-SPIKE-03"}


def tracked_files(root: Path) -> list[str]:
    listing = subprocess.run(["git", "ls-files"], cwd=root, capture_output=True, text=True, check=True)
    return sorted(listing.stdout.splitlines())


def check(root: Path, files: list[str]) -> tuple[list[str], list[str]]:
    """``(dangling, duplicates)`` as sorted report lines."""
    texts = {
        name: (root / name).read_text(encoding="utf-8", errors="replace")
        for name in files
        if name.endswith((".md", ".py", ".yaml", ".yml")) and (root / name).is_file()
    }
    defined: dict[str, set[str]] = {}
    duplicates: list[str] = []
    for kind, (sources, pattern) in DEFINITIONS.items():
        found = Counter(match for name in sources for match in re.findall(pattern, texts.get(name, ""), re.MULTILINE))
        defined[kind] = set(found)
        duplicates += [f"{key} is defined {count} times" for key, count in found.items() if count > 1]
    defined["WP"] |= SPIKES
    # An ADR is defined by its own file or by a heading in any ADR file.
    defined["ADR"] = {match.group(0) for name in texts if (match := re.match(r"ADR-\d{3}", name))}
    defined["ADR"] |= {
        key
        for name, text in texts.items()
        if name.startswith("ADR-")
        for key in re.findall(r"^#{1,4} (ADR-\d{3})\b", text, re.MULTILINE)
    }
    where: dict[str, set[str]] = {}
    for name, text in texts.items():
        if name.startswith(SKIPPED):
            continue
        for kind, pattern in REFERENCE.items():
            for key in pattern.findall(text):
                if key not in defined[kind]:
                    where.setdefault(key, set()).add(name)
    dangling = [f"{key} <- {', '.join(sorted(names))}" for key, names in where.items()]
    return sorted(dangling), sorted(duplicates)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    root = parser.parse_args(argv).root
    dangling, duplicates = check(root, tracked_files(root))
    for title, lines in (("dangling", dangling), ("duplicate", duplicates)):
        print(f"{len(lines)} {title}")
        for line in lines:
            print(f"  {line}")
    return 1 if dangling else 0


if __name__ == "__main__":
    sys.exit(main())

"""Fail when an installed dependency has a licence that is not allowed (TOOL-LIC-060).

With ``--wheel`` only what the built package brings with it is judged: its requirements and theirs, with every
extra a user can install but not ``dev``. Each must be installed here, so that its licence can be read.
"""

from __future__ import annotations

import argparse
import datetime
import json
import re
import sys
import tomllib
import zipfile
from collections.abc import Iterable, Sequence
from dataclasses import asdict, dataclass
from email.parser import Parser
from importlib.metadata import Distribution, distributions
from pathlib import Path

__all__ = ["AllowEntry", "Result", "check", "judge_expression", "judge_name", "load_allow", "main", "normalise",
           "shipped"]

# Ordered so that AND is min() and OR is max().
DENIED, UNKNOWN, ALLOWED = 0, 1, 2
_STATUS = ("denied", "unknown", "allowed")

_ALLOWED_IDS = (
    "MIT", "MIT-0", "BSD-2-Clause", "BSD-3-Clause", "ISC", "Apache-2.0", "PSF-2.0", "Python-2.0",
    "LGPL-2.1", "LGPL-2.1-only", "LGPL-2.1-or-later", "LGPL-3.0", "LGPL-3.0-only", "LGPL-3.0-or-later",
    "MPL-2.0", "Unlicense", "OFL-1.1",
)  # fmt: skip
_ALIASES = (
    "MIT License", "Apache License 2.0", "Apache Software License", "BSD License",
    "Mozilla Public License 2.0 (MPL 2.0)", "Python Software Foundation License", "ISC License (ISCL)",
    "GNU Lesser General Public License v3 (LGPLv3)", "GNU Lesser General Public License v3 or later (LGPLv3+)",
    "GNU Lesser General Public License v2.1 (LGPLv2.1)",
    "GNU Lesser General Public License v2.1 or later (LGPLv2.1+)",
)  # fmt: skip
_ALLOWED = frozenset(name.casefold() for name in (*_ALLOWED_IDS, *_ALIASES))
# What follows WITH may also take rights away, so only SPDX exceptions that add permissions are known here.
_EXCEPTIONS = frozenset({"llvm-exception", "classpath-exception-2.0", "gcc-exception-3.1"})
# The lookbehinds keep LGPL and "Lesser/Library General Public License" out.
_DENIED = re.compile(
    r"(?<![a-z])(?:agpl|gpl|epl|sspl)(?![a-uw-z])|cc[- ]by[- ]nc|affero|eclipse public|server side public"
    r"|(?<!lesser )(?<!library )general public license",
    re.IGNORECASE,
)
_OPERATORS = ("AND", "OR", "WITH", "(", ")")
_FIELDS = ("name", "version", "licence", "reason", "reviewer", "date")


@dataclass(frozen=True)
class AllowEntry:
    name: str
    version: str
    licence: str
    reason: str
    reviewer: str
    date: str

    def matches(self, name: str, version: str) -> bool:
        if normalise(name) != normalise(self.name):
            return False
        if self.version.endswith(".*"):
            return version.startswith(self.version[:-1])
        return version == self.version


@dataclass(frozen=True)
class Result:
    name: str
    version: str
    licence: str
    status: str

    @property
    def ok(self) -> bool:
        return self.status in ("allowed", "override")


def normalise(name: str) -> str:
    """PEP 503 normalised project name."""
    return re.sub(r"[-_.]+", "-", name).lower()


def judge_name(name: str) -> int:
    """Judge one licence id or free-text name, without reading it as an expression."""
    if name.strip().casefold() in _ALLOWED:
        return ALLOWED
    return DENIED if _DENIED.search(name) else UNKNOWN


class _Parser:
    """``or := and (OR and)*; and := atom (AND atom)*; atom := "(" or ")" | id [WITH id]``."""

    def __init__(self, text: str) -> None:
        self.tokens: list[str] = re.findall(r"[()]|[^\s()]+", text)
        self.pos = 0

    def peek(self) -> str:
        return self.tokens[self.pos].upper() if self.pos < len(self.tokens) else ""

    def take_id(self) -> str:
        if self.peek() in ("", *_OPERATORS):
            raise ValueError("licence id expected")
        self.pos += 1
        return self.tokens[self.pos - 1]

    def any_of(self) -> int:
        verdict = self.all_of()
        while self.peek() == "OR":
            self.pos += 1
            verdict = max(verdict, self.all_of())
        return verdict

    def all_of(self) -> int:
        verdict = self.atom()
        while self.peek() == "AND":
            self.pos += 1
            verdict = min(verdict, self.atom())
        return verdict

    def atom(self) -> int:
        if self.peek() == "(":
            self.pos += 1
            verdict = self.any_of()
            if self.peek() != ")":
                raise ValueError("unclosed parenthesis")
            self.pos += 1
            return verdict
        verdict = judge_name(self.take_id())
        if self.peek() == "WITH":
            self.pos += 1
            if self.take_id().casefold() not in _EXCEPTIONS:
                verdict = min(verdict, UNKNOWN)  # it may restrict, as Commons-Clause does, instead of permit
        return verdict


def judge_expression(text: str) -> int:
    """Judge an SPDX expression or a known free-text name; anything malformed is not allowed."""
    if text.strip().casefold() in _ALLOWED:
        return ALLOWED
    parser = _Parser(text)
    try:
        verdict = parser.any_of()
        if parser.pos != len(parser.tokens):
            raise ValueError("trailing text")
    except (ValueError, RecursionError):
        # "GPL v3" is not SPDX, but it must not become something an allow entry can rescue.
        return DENIED if _DENIED.search(text) else UNKNOWN
    return verdict


def _licence_of(dist: Distribution) -> tuple[str, int]:
    meta = dist.metadata
    expression = str((meta.get_all("License-Expression") or [""])[0]).strip()
    if expression:
        return expression, judge_expression(expression)
    text = str((meta.get_all("License") or [""])[0]).strip()
    # A whole licence text is no identifier.
    if text and text != "UNKNOWN" and "\n" not in text and len(text) <= 100:
        return text, judge_expression(text)
    names = [
        str(line).split(" :: ")[-1]
        for line in meta.get_all("Classifier") or []
        if str(line).startswith("License ::") and str(line) != "License :: OSI Approved"
    ]
    return " AND ".join(names), min(map(judge_name, names), default=UNKNOWN)


def check(dists: Iterable[Distribution], allow: Sequence[AllowEntry]) -> list[Result]:
    """Judge every distribution except the project itself, sorted by name."""
    results: list[Result] = []
    for dist in dists:
        name = str((dist.metadata.get_all("Name") or ["?"])[0])
        if normalise(name) == "ectt":
            continue
        version = str((dist.metadata.get_all("Version") or ["?"])[0])
        licence, verdict = _licence_of(dist)
        status = _STATUS[verdict]
        if verdict == UNKNOWN and any(entry.matches(name, version) for entry in allow):
            status = "override"
        results.append(Result(name, version, licence, status))
    return sorted(results, key=lambda r: (normalise(r.name), r.version))


def shipped(wheel: Path, dists: Iterable[Distribution]) -> tuple[list[Distribution], list[str]]:
    """``(installed distributions the wheel needs, names of those not installed)``.

    Environment markers are read for this machine, so run it on each platform that is shipped.
    Raises OSError or ValueError when the wheel cannot be read.
    """
    from packaging.requirements import Requirement  # a development dependency; only this check needs it

    if wheel.is_dir():
        found = sorted(wheel.glob("ectt-*.whl"))
        if len(found) != 1:
            raise ValueError(f"expected one ectt wheel in the folder, found {len(found)}")
        wheel = found[0]
    try:
        with zipfile.ZipFile(wheel) as archive:
            name = next((n for n in archive.namelist() if n.endswith(".dist-info/METADATA")), None)
            if name is None:
                raise ValueError("no METADATA in it")
            metadata = Parser().parsestr(archive.read(name).decode("utf-8"))
    except zipfile.BadZipFile as error:
        raise ValueError(str(error)) from error

    installed = {normalise(str((d.metadata.get_all("Name") or ["?"])[0])): d for d in dists}
    extras = [e for e in metadata.get_all("Provides-Extra") or [] if e != "dev"]
    pending = [(line, ("", *extras)) for line in metadata.get_all("Requires-Dist") or []]
    needed: dict[str, Distribution] = {}
    missing: set[str] = set()
    seen: set[tuple[str, tuple[str, ...]]] = set()
    while pending:
        line, asked = pending.pop()
        requirement = Requirement(line)
        if requirement.marker and not any(requirement.marker.evaluate({"extra": extra}) for extra in asked):
            continue
        key = normalise(requirement.name)
        chosen = ("", *sorted(requirement.extras))
        if (key, chosen) in seen:
            continue
        seen.add((key, chosen))
        dist = installed.get(key)
        if dist is None:
            missing.add(key)
            continue
        needed[key] = dist
        pending += [(further, chosen) for further in dist.metadata.get_all("Requires-Dist") or []]
    return list(needed.values()), sorted(missing)


def load_allow(path: Path) -> list[AllowEntry]:
    """Read the allow file. Raises OSError or ValueError when it cannot be trusted."""
    tables = tomllib.loads(path.read_text(encoding="utf-8")).get("allow", [])
    if not isinstance(tables, list) or not all(isinstance(table, dict) for table in tables):
        raise ValueError("'allow' must be an array of tables ([[allow]])")
    entries: list[AllowEntry] = []
    for number, table in enumerate(tables, start=1):
        values: dict[str, str] = {}
        for field in _FIELDS:
            value = table.get(field)
            if field == "date" and isinstance(value, datetime.date):
                value = value.isoformat()
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"[[allow]] entry {number}: field '{field}' is missing or not a string")
            values[field] = value.strip()
        entries.append(AllowEntry(**values))
    return entries


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="print every distribution and its verdict")
    parser.add_argument("--allow-file", type=Path, default=Path(__file__).with_name("licence-allow.toml"))
    parser.add_argument("--wheel", type=Path, help="judge only what this wheel (or the one in this folder) needs")
    args = parser.parse_args(argv)
    try:
        allow = load_allow(args.allow_file)
    except (OSError, ValueError) as error:
        print(f"licence check: bad allow file {args.allow_file}: {error}", file=sys.stderr)
        return 2
    missing: list[str] = []
    if args.wheel is None:
        judged: Iterable[Distribution] = distributions()
    else:
        try:
            judged, missing = shipped(args.wheel, distributions())
        except (OSError, ValueError) as error:
            print(f"licence check: bad wheel {args.wheel}: {error}", file=sys.stderr)
            return 2
    results = check(judged, allow) + [Result(name, "?", "not installed", "missing") for name in missing]
    bad = [r for r in results if not r.ok]
    if args.json:
        print(json.dumps([asdict(r) for r in results], indent=2))
    elif bad:
        rows = [("name", "version", "licence", "status"), *((r.name, r.version, r.licence, r.status) for r in bad)]
        widths = [max(len(row[i]) for row in rows) for i in range(4)]
        for row in rows:
            print("  ".join(cell.ljust(width) for cell, width in zip(row, widths, strict=True)).rstrip())
    else:
        print(f"licence check: {len(results)} distributions, all allowed")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

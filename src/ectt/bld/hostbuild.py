# implements: DSN-BLD-010
"""Build a generated harness and its unit with the host GCC.

The harness has no ``main``: this module finds its test functions
(``void ectt_test_<name>(void)``) and the test cases generated into it, writes
a driver that runs them and handles
``--ectt-select <name>`` (the flag ``ectt.exh.runner`` passes), and compiles and
links. The compiler and its base flags come from the built-in ``gcc``
configuration; it is run with argument lists, never through a shell.

Satisfies: TOOL-EXE-010 (build half).
"""

from __future__ import annotations

import re
import subprocess
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from pathlib import Path

from ectt.bld.errors import BldError
from ectt.tch.builtin import GCC_HOST_CONFIG_NAME, built_in_host_configs

__all__ = [
    "HARNESS_INCLUDES",
    "GeneratedCase",
    "HostBuildError",
    "argument_files",
    "build_host_executable",
    "find_cases",
    "find_tests",
    "included_files",
    "kept_lines",
]

_STRING_LITERAL = re.compile(r'"(?:\\.|[^"\\\n])*"')
_TEST_DEFINITION = re.compile(r"\bvoid\s+ectt_test_(\w+)\s*\(\s*(?:void\s*)?\)\s*\{")

_CASE_SECTION_START = "/* ectt:generated-cases begin */"
_CASE_MARKER = re.compile(r"^/\* ectt:case (\S+) (ectt_run_case_\w+) ([0-9a-f]{64}) \*/$", re.MULTILINE)

# Force-included into the harness only. A unit or test that prints without a
# newline would otherwise glue its text to the next protocol line.
_TRANSPORT_HEADER = r"""#include <stdio.h>
#include <string.h>
static inline void ectt_stream_write(const char *text) {
    if (strcmp(text, "RESULT ") == 0 || strcmp(text, "FAILURE ") == 0) {
        fputc('\n', stdout);
    }
    fputs(text, stdout);
}
#define ECTT_STREAM_WRITE(text) ectt_stream_write(text)
"""
#: The headers that puts in front of the harness: preprocessing it without them can take other branches.
HARNESS_INCLUDES = ("-include", "stdio.h", "-include", "string.h")


class HostBuildError(BldError):
    """The host build failed; ``diagnostics`` holds the compiler's own lines."""

    def __init__(
        self,
        message: str,
        *,
        reason: str = "compile_failed",
        path: Path | str | None = None,
        diagnostics: Sequence[str] = (),
    ) -> None:
        super().__init__(message, reason=reason, path=path)
        self.diagnostics = tuple(diagnostics)


def _gcc(arguments: Sequence[str], *, cwd: Path) -> str:
    config = next(c for c in built_in_host_configs() if c.name == GCC_HOST_CONFIG_NAME)
    command = [
        config.invocation.executable,
        *config.debug_flags,
        *config.optimization_flags.get("none", ()),
        *arguments,
    ]
    try:
        completed = subprocess.run(
            # gcc writes UTF-8, whatever the code page: paths must survive to be opened again.
            command, cwd=str(cwd), capture_output=True, encoding="utf-8", errors="replace", check=False
        )
    except FileNotFoundError as exc:
        raise HostBuildError(
            f"compiler '{config.invocation.executable}' is not on the PATH", reason="compiler_not_found"
        ) from exc
    if completed.returncode != 0:
        raise HostBuildError(
            "the host build failed", diagnostics=completed.stderr.splitlines()
        )
    return completed.stdout


def find_tests(harness: Path, *, cwd: Path, cflags: Sequence[str]) -> tuple[str, ...]:
    """Names of the tests the harness defines, in source order.

    Read from the preprocessed text, so comments and disabled blocks do not count.
    """
    text = _gcc(["-E", "-P", f"-I{cwd}", *cflags, str(harness)], cwd=cwd)
    return tuple(_TEST_DEFINITION.findall(_STRING_LITERAL.sub('""', text)))


_LINE_MARKER = re.compile(r'^# \d+ "((?:[^"\\]|\\.)*)"', re.MULTILINE)


def _marked(name: str, cwd: Path) -> Path:
    """The file a line marker names."""
    path = Path(re.sub(r"\\(.)", r"\1", name))
    return (path if path.is_absolute() else cwd / path).resolve()


def included_files(sources: Sequence[Path], *, cwd: Path, cflags: Sequence[str], root: Path) -> set[Path]:
    """The files below ``root`` that preprocessing ``sources`` reads, the sources among them.

    A source that does not preprocess contributes nothing; the build reports why.
    """
    found: set[Path] = set()
    base = root.resolve()
    for source in sources:
        try:
            text = _gcc(["-E", f"-I{cwd}", *cflags, str(source)], cwd=cwd)
        except HostBuildError:
            continue
        for name in set(_LINE_MARKER.findall(text)):
            if name.startswith("<"):
                continue  # <built-in>, <command-line>
            path = _marked(name, cwd)
            if path.is_relative_to(base) and path.is_file():
                found.add(path)
    return found


def kept_lines(source: Path, *, cwd: Path, cflags: Sequence[str], files: Collection[Path]) -> list[str] | None:
    """The lines of ``files`` that preprocessing ``source`` keeps, as written; None when it cannot be told.

    Conditionals are decided and no macro is expanded, so the text does not follow the compiler's own headers.
    """
    try:
        # GCC refuses that mode together with -Wunused-macros, a usual warning flag.
        # -dI keeps the #include lines: which header a conditional takes can be all that changes.
        mode = ["-E", "-fdirectives-only", "-dI", f"-I{cwd}", *cflags, "-Wno-unused-macros"]
        text = _gcc([*mode, str(source)], cwd=cwd)
    except HostBuildError:
        return None
    kept: list[str] = []
    wanted = False
    for line in text.split("\n"):
        marker = _LINE_MARKER.match(line)
        if marker:
            wanted = not marker[1].startswith("<") and _marked(marker[1], cwd) in files
        elif wanted and line.strip():
            kept.append(line.rstrip())
    return kept


def _split_arguments(text: str) -> list[str]:
    """The arguments of a response file, split as GCC splits them: a backslash escapes, also inside quotes."""
    words: list[str] = []
    word: list[str] | None = None
    quote = ""
    characters = iter(text)
    for char in characters:
        if char.isspace() and not quote:
            if word is not None:
                words.append("".join(word))
            word = None
            continue
        word = [] if word is None else word
        if char == "\\":
            word.append(next(characters, ""))
        elif char == quote:
            quote = ""
        elif char in "\"'" and not quote:
            quote = char
        else:
            word.append(char)
    if word is not None:
        words.append("".join(word))
    return words


def argument_files(cflags: Sequence[str], *, cwd: Path) -> dict[Path, bool]:
    """The files GCC takes more arguments from: every ``@file``, nested ones too, and ``-specs=`` files.

    False marks one whose effect cannot be told: it cannot be read here (GCC also looks for a specs file in
    its own folders), or it is a specs file that includes another.
    """
    found: dict[Path, bool] = {}
    pending = list(reversed(cflags))
    while pending:
        argument = pending.pop()
        if argument.startswith(("-Wa,", "-Wl,", "-Wp,")):  # the program behind reads an ``@file`` too
            pending += reversed(argument[4:].split(","))
            continue
        specs = True
        if argument in ("-specs", "--specs") and pending:
            name = pending.pop()
        elif argument.startswith(("-specs=", "--specs=")):
            name = argument.partition("=")[2]
        elif argument.startswith("@"):
            name, specs = argument[1:], False
        else:
            continue
        path = cwd / name  # also of a nested one: GCC reads it from its working folder
        if path in found:
            continue
        try:
            text = path.read_bytes().decode("utf-8", errors="replace")
        except (OSError, ValueError):
            found[path] = False
            continue
        found[path] = not (specs and re.search(r"^%include", text, re.MULTILINE))
        if not specs:
            pending += reversed(_split_arguments(text))
    return found


@dataclass(frozen=True)
class GeneratedCase:
    """One test case generated into the harness, as its marker records it."""

    case_id: str
    function: str
    digest: str


def find_cases(harness: Path) -> tuple[GeneratedCase, ...]:
    """The generated cases of a harness; the section follows every user region."""
    text = harness.read_text(encoding="utf-8")
    start = text.rfind(_CASE_SECTION_START)
    if start < 0:
        return ()
    return tuple(GeneratedCase(*found) for found in _CASE_MARKER.findall(text[start:]))


def _driver(tests: Sequence[str], cases: Sequence[GeneratedCase]) -> str:
    # A generated case opens and closes its own test; a hand-written one does not.
    entries = [(name, f"ectt_test_{name}", 0) for name in tests]
    entries += [(case.case_id, case.function, 1) for case in cases]
    declarations = "".join(f"void {function}(void);\n" for _name, function, _own in entries)
    rows = "".join(f'    {{"{name}", {function}, {own}}},\n' for name, function, own in entries)
    return f"""/* Generated by ectt - do not edit. Runs the harness's tests. */
#include <stdio.h>
#include <string.h>

void ectt_begin_test(const char *test_id);
void ectt_end_test(void);
void ectt_run_setup(void);
void ectt_run_teardown(void);
{declarations}
static const struct {{
    const char *name;
    void (*run)(void);
    int reports_itself;
}} ectt_tests[] = {{
{rows}}};

int main(int argc, char **argv) {{
    const char *selected = 0;
    unsigned ran = 0;
    unsigned i;
    /* A crash must not lose the lines already written. */
    setvbuf(stdout, NULL, _IONBF, 0);
    if (argc == 3 && strcmp(argv[1], "--ectt-select") == 0) {{
        selected = argv[2];
    }} else if (argc != 1) {{
        return 2;
    }}
    for (i = 0; i < sizeof ectt_tests / sizeof ectt_tests[0]; i++) {{
        if (selected != 0 && strcmp(selected, ectt_tests[i].name) != 0) {{
            continue;
        }}
        ectt_run_setup();
        if (!ectt_tests[i].reports_itself) {{
            ectt_begin_test(ectt_tests[i].name);
        }}
        ectt_tests[i].run();
        if (!ectt_tests[i].reports_itself) {{
            ectt_end_test();
        }}
        ectt_run_teardown();
        ran++;
    }}
    return ran > 0 ? 0 : 2;
}}
"""


def build_host_executable(
    *,
    harness: Path,
    sources: Sequence[Path],
    tests: Sequence[str],
    build_dir: Path,
    cwd: Path,
    cflags: Sequence[str],
    cases: Sequence[GeneratedCase] = (),
    separate_objects: bool = False,
) -> Path:
    """Compile the harness, driver and ``sources`` into an executable in ``build_dir``.

    ``cwd`` is the project root: it is on the include path, and relative paths in
    ``cflags`` resolve against it.
    """
    driver = build_dir / "ectt_main.c"
    transport = build_dir / "ectt_transport.h"
    harness_object = build_dir / "ectt_harness.o"
    executable = build_dir / "ectt_tests.exe"
    driver.write_text(_driver(tests, cases), encoding="utf-8", newline="\n")
    transport.write_text(_TRANSPORT_HEADER, encoding="utf-8", newline="\n")
    common = [f"-I{cwd}", *cflags]
    _gcc([*common, "-include", str(transport), "-c", str(harness), "-o", str(harness_object)], cwd=cwd)
    linked = [str(source) for source in sources]
    if separate_objects:
        # gcc names coverage notes after the object, so two files called calc.c must not share a name.
        for number, source in enumerate(sources):
            if Path(source).suffix.lower() != ".c":
                continue  # an object or library has nothing to compile
            unit_object = build_dir / f"ectt_{number}_{Path(source).stem}.o"
            _gcc([*common, "-c", str(source), "-o", str(unit_object)], cwd=cwd)
            linked[number] = str(unit_object)
    _gcc([*common, str(driver), str(harness_object), *linked, "-o", str(executable)], cwd=cwd)
    return executable

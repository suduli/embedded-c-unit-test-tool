# implements: TOOL-ING-080
"""Import of IDE project files into the compilation-database model (WP-ING-02).

Reads Keil uVision (``.uvprojx``), IAR Embedded Workbench (``.ewp``) and
Eclipse / STM32CubeIDE (``.cproject`` with ``.project``) projects. Paths are
POSIX, relative to the directory holding the project file.

Anything that would change how a file is compiled but is not modelled here
(per-file or per-group options, unknown path variables) is a named error, never
silently dropped. Include paths and sources that the IDE adds on its own (Keil
run-time environment packs, toolchain headers) are not in the project file and
are therefore not imported.

Satisfies: TOOL-ING-080.
"""

from __future__ import annotations

import os
import posixpath
import re
import shlex
import xml.etree.ElementTree as ET
from collections.abc import Iterable, Sequence
from pathlib import Path

from ectt.ing.errors import IngestionError
from ectt.ing.model import CompilationDatabase, CompilerInvocation, TranslationUnit

__all__ = [
    "IdeProjectError",
    "import_eclipse_project",
    "import_iar_project",
    "import_keil_project",
]

_KEIL_C_FILE = "1"
_LINK_IS_FILE = "1"
_PARENT_LOCATION = re.compile(r"^(?:PARENT-(\d+)-)?PROJECT_LOC(?:/(.*))?$")
_INCLUDE_OPTIONS = ("option.includepaths", "option.include.paths")
_DEFINE_OPTIONS = ("option.definedsymbols", "option.preprocessor.def.symbols")


class IdeProjectError(IngestionError):
    """Raised when an IDE project cannot be imported faithfully."""


def _read_xml(path: Path) -> ET.Element:
    try:
        data = path.read_bytes()
    except OSError as exc:
        raise IdeProjectError(f"cannot read project file: {exc}", reason="project_file_not_found", path=path) from exc
    # No IDE writes a document type; refusing it rules out entity expansion.
    if b"<!DOCTYPE" in data or b"<!ENTITY" in data:
        raise IdeProjectError("project file declares a document type", reason="invalid_xml", path=path)
    try:
        return ET.fromstring(data)
    except ET.ParseError as exc:
        raise IdeProjectError(f"project file is not well-formed XML: {exc}", reason="invalid_xml", path=path) from exc


def _choose(configurations: dict[str, ET.Element], wanted: str | None, path: Path) -> tuple[str, ET.Element]:
    names = ", ".join(sorted(configurations))
    if wanted is None:
        if len(configurations) != 1:
            raise IdeProjectError(
                f"choose one build configuration of: {names or 'none found'}",
                reason="configuration_required",
                path=path,
            )
        return next(iter(configurations.items()))
    if wanted not in configurations:
        raise IdeProjectError(
            f"no build configuration '{wanted}'; the project has: {names}",
            reason="unknown_configuration",
            path=path,
        )
    return wanted, configurations[wanted]


def _clean(text: str) -> str:
    return posixpath.normpath(text.strip().strip('"').replace("\\", "/"))


def _database(
    directory: Path,
    configuration: str,
    sources: Iterable[str],
    *,
    includes: Sequence[str],
    definitions: Sequence[str],
    executable: str,
    flags: Sequence[str] = (),
) -> CompilationDatabase:
    common = [f"-I{include}" for include in includes] + [f"-D{item}" for item in definitions] + list(flags)
    units = tuple(
        TranslationUnit(
            source_path=source,
            working_directory=directory.as_posix(),
            include_paths=tuple(includes),
            preprocessor_definitions=tuple(definitions),
            compiler_invocation=CompilerInvocation(
                executable=executable,
                arguments=(*common, source),
                residual_flags=tuple(flags),
            ),
        )
        for source in sorted(set(sources))
    )
    return CompilationDatabase(translation_units=units, build_tag=configuration)


# --- Keil uVision ------------------------------------------------------------


def _keil_sources(target: ET.Element, path: Path) -> Iterable[str]:
    for group in target.iterfind("Groups/Group"):
        group_option = group.find("GroupOption")
        _refuse_keil_override(group_option, group.findtext("GroupName", ""), path)
        if group_option is not None and group_option.findtext("CommonProperty/IncludeInBuild") == "0":
            continue
        for entry in group.iterfind("Files/File"):
            option = entry.find("FileOption")
            _refuse_keil_override(option, entry.findtext("FileName", ""), path)
            if option is not None and option.findtext("CommonProperty/IncludeInBuild") == "0":
                continue
            if entry.findtext("FileType") == _KEIL_C_FILE:
                yield _clean(entry.findtext("FilePath", ""))


def _refuse_keil_override(option: ET.Element | None, name: str, path: Path) -> None:
    if option is None:
        return
    for controls in option.iter("VariousControls"):
        if any((child.text or "").strip() for child in controls):
            raise IdeProjectError(
                f"'{name}' has its own compiler options, which are not imported",
                reason="unsupported_override",
                path=path,
            )


def import_keil_project(project_file: Path | str, *, target: str | None = None) -> CompilationDatabase:
    """Import the C files of one Keil uVision target."""
    path = Path(project_file)
    targets = {t.findtext("TargetName", ""): t for t in _read_xml(path).iterfind("Targets/Target")}
    name, chosen = _choose(targets, target, path)
    controls = chosen.find("TargetOption/TargetArmAds/Cads/VariousControls")
    if controls is None:
        raise IdeProjectError("target has no Arm C compiler settings", reason="unsupported_toolchain", path=path)
    flags = shlex.split(controls.findtext("MiscControls", "") or "", posix=False)
    flags += [f"-U{item}" for item in re.split(r"[,\s]+", controls.findtext("Undefine", "") or "") if item]
    return _database(
        path.resolve().parent,
        name,
        _keil_sources(chosen, path),
        includes=[_clean(item) for item in (controls.findtext("IncludePath", "") or "").split(";") if item.strip()],
        definitions=[item for item in re.split(r"[,\s]+", controls.findtext("Define", "") or "") if item],
        executable="armclang" if chosen.findtext("uAC6") == "1" else "armcc",
        flags=flags,
    )


# --- IAR Embedded Workbench ----------------------------------------------------


def _iar_path(text: str, path: Path) -> str:
    expanded = text.replace("$PROJ_DIR$\\", "").replace("$PROJ_DIR$/", "").replace("$PROJ_DIR$", ".")
    if re.search(r"\$[A-Za-z0-9_]+\$", expanded):
        raise IdeProjectError(f"cannot resolve '{text}'", reason="unresolved_variable", path=path)
    return _clean(expanded)


def _iar_sources(node: ET.Element, configuration: str, path: Path) -> Iterable[str]:
    for child in node:
        if child.tag not in ("group", "file"):
            continue
        if any(item.text == configuration for item in child.iterfind("excluded/configuration")):
            continue
        name = child.findtext("name", "")
        if child.find("configuration") is not None:
            raise IdeProjectError(
                f"'{name}' has its own compiler options, which are not imported",
                reason="unsupported_override",
                path=path,
            )
        if child.tag == "group":
            yield from _iar_sources(child, configuration, path)
        elif name.lower().endswith(".c"):
            yield _iar_path(name, path)


def import_iar_project(project_file: Path | str, *, configuration: str | None = None) -> CompilationDatabase:
    """Import the C files of one IAR configuration."""
    path = Path(project_file)
    root = _read_xml(path)
    configurations = {c.findtext("name", ""): c for c in root.iterfind("configuration")}
    name, chosen = _choose(configurations, configuration, path)
    compiler = next((s for s in chosen.iterfind("settings") if s.findtext("name", "").startswith("ICC")), None)
    if compiler is None:
        raise IdeProjectError("configuration has no C compiler settings", reason="unsupported_toolchain", path=path)
    options = {
        option.findtext("name", ""): [text for state in option.iterfind("state") if (text := (state.text or "").strip())]
        for option in compiler.iterfind("data/option")
    }
    flags = [part for item in options.get("PreInclude", []) for part in ("--preinclude", _iar_path(item, path))]
    return _database(
        path.resolve().parent,
        name,
        _iar_sources(root, name, path),
        includes=[_iar_path(item, path) for item in options.get("CCIncludePath2", [])],
        definitions=options.get("CCDefines", []),
        executable=compiler.findtext("name", "").lower(),
        flags=flags,
    )


# --- Eclipse / STM32CubeIDE ----------------------------------------------------


def _eclipse_include(value: str, configuration: str, path: Path) -> str:
    text = value.strip().strip('"').replace("\\", "/")
    if text.startswith("${ProjDirPath}"):
        return _clean("." + text[len("${ProjDirPath}") :])
    if "${" in text:
        raise IdeProjectError(f"cannot resolve '{value}'", reason="unresolved_variable", path=path)
    if posixpath.isabs(text) or re.match(r"^[A-Za-z]:", text):
        return _clean(text)
    # Relative include paths are relative to the build directory <project>/<configuration>.
    return _clean(posixpath.join(configuration, text))


def _eclipse_values(configuration: ET.Element, suffixes: tuple[str, ...]) -> list[str]:
    found: list[str] = []
    for tool in configuration.iter("tool"):
        if "c.compiler" not in tool.get("superClass", ""):
            continue
        for option in tool.iterfind("option"):
            if option.get("superClass", "").endswith(suffixes):
                found.extend(item.get("value", "") for item in option.iterfind("listOptionValue"))
    return found


def _excluded_paths(configuration: ET.Element, path: Path) -> tuple[str, ...]:
    found: list[str] = []
    for entry in configuration.iterfind("sourceEntries/entry"):
        for item in entry.get("excluding", "").split("|"):
            if "*" in item or "?" in item:
                raise IdeProjectError(
                    f"source exclusion pattern '{item}' is not supported", reason="unsupported_override", path=path
                )
            if item:
                found.append(posixpath.join(entry.get("name", ""), item))
    return tuple(found)


def _is_excluded(name: str, excluded: tuple[str, ...]) -> bool:
    return any(name == item or name.startswith(item.rstrip("/") + "/") for item in excluded)


def _link_target(link: ET.Element, path: Path) -> str:
    location = (link.findtext("location") or "").strip()
    if location:
        return _clean(location)
    uri = (link.findtext("locationURI") or "").strip()
    match = _PARENT_LOCATION.match(uri)
    if match is None:
        raise IdeProjectError(f"cannot resolve linked resource '{uri}'", reason="unresolved_variable", path=path)
    parents = int(match.group(1) or 0)
    return _clean(posixpath.join(*([".."] * parents), match.group(2) or "."))


def import_eclipse_project(project_dir: Path | str, *, configuration: str | None = None) -> CompilationDatabase:
    """Import the C files of one Eclipse / STM32CubeIDE build configuration.

    Sources are the linked ``.c`` files of ``.project`` plus the ``.c`` files
    inside the project directory, outside the build output directories.
    """
    directory = Path(project_dir).resolve()
    path = directory / ".cproject"
    configurations = {c.get("name", ""): c for c in _read_xml(path).iter("configuration") if c.get("name")}
    name, chosen = _choose(configurations, configuration, path)
    if chosen.find(".//fileInfo") is not None or len(chosen.findall(".//folderInfo")) > 1:
        raise IdeProjectError(
            "some files or folders have their own compiler options, which are not imported",
            reason="unsupported_override",
            path=path,
        )
    excluded = _excluded_paths(chosen, path)

    sources: list[str] = []
    project_file = directory / ".project"
    for link in _read_xml(project_file).iterfind("linkedResources/link"):
        virtual = link.findtext("name", "")
        if _is_excluded(virtual, excluded):
            continue
        if link.findtext("type") != _LINK_IS_FILE:
            raise IdeProjectError(
                f"linked folder '{virtual}' is not supported", reason="unsupported_override", path=project_file
            )
        if virtual.lower().endswith(".c"):
            sources.append(_link_target(link, project_file))

    for current, folders, files in os.walk(directory):
        relative = Path(current).relative_to(directory)
        if relative == Path("."):
            folders[:] = [folder for folder in folders if folder not in configurations]
        for file in files:
            local = (relative / file).as_posix()
            if file.lower().endswith(".c") and not _is_excluded(local, excluded):
                sources.append(local)

    return _database(
        directory,
        name,
        sources,
        includes=[_eclipse_include(v, name, path) for v in _eclipse_values(chosen, _INCLUDE_OPTIONS)],
        definitions=_eclipse_values(chosen, _DEFINE_OPTIONS),
        executable="arm-none-eabi-gcc",
    )

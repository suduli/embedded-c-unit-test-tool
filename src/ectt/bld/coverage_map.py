# implements: TOOL-COV-050 (the application step of WP-COV-05)
"""Map analysis-model unit paths onto the gcov ``file`` names.

gcov records every source file under the path the compiler was invoked with,
which need not match the analysis model's unit path: the model stores a
POSIX-normalized relative path, while gcov may record the file relative to the
compile working directory or absolutely, with the working directory recorded
beside it. Before a measurement can be matched to a unit, exactly one gcov
``file`` name must be selected for the unit's path.

The mapping is a pure string function over the gcov document — no filesystem
access — and it refuses instead of guessing:

- both sides are normalized to relative POSIX form (drive letters and leading
  slashes stripped, ``.`` segments dropped, backslashes folded to ``/``),
  mirroring ``ectt.ana.persist``'s unit-path normalization;
- a relative gcov name matches when it equals the unit path;
- an absolute gcov name matches when the document records a
  ``current_working_directory`` and stripping it leaves exactly the unit path,
  or when ``root`` is given and ``root/<unit path>`` equals the name;
- zero matches refuse with ``no_match`` — files that merely share the unit's
  basename are named in the detail and never selected, because two different
  directories legitimately hold files with the same basename;
- more than one match refuses with ``ambiguous_match``.

The returned name is the gcov ``file`` value exactly as recorded, because
``ectt.cov.measure_mcdc`` matches measurements on that raw name.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from ectt.bld.errors import BldError

if TYPE_CHECKING:
    from ectt.cov.model import GcovDocument

__all__ = ["GcovFileMapError", "map_unit_path_to_gcov_file"]


class GcovFileMapError(BldError):
    """A unit path could not be mapped onto exactly one gcov ``file`` name."""

    def __init__(self, message: str, *, reason: str, unit: str) -> None:
        super().__init__(message, reason=reason, path=unit)
        self.unit = unit


def _normalized_relative(value: str) -> str:
    """Relative POSIX form: drive letters, leading slashes, ``.`` parts dropped."""
    text = value.replace("\\", "/")
    if len(text) >= 2 and text[1] == ":":
        text = text[2:]
    return "/".join(part for part in text.split("/") if part and part != ".")


def _is_absolute(value: str) -> bool:
    return value.startswith("/") or (len(value) >= 2 and value[1] == ":")


def _tail_under_working_directory(name: str, working_directory: str | None) -> str | None:
    """The name under the recorded working directory, else None (never guessed)."""
    directory = _normalized_relative(working_directory or "")
    if not directory:
        return None
    prefix = f"{directory}/"
    normalized = _normalized_relative(name)
    return normalized[len(prefix):] if normalized.startswith(prefix) else None


def map_unit_path_to_gcov_file(
    unit_path: str, document: GcovDocument, *, root: str | None = None
) -> str:
    """Return the gcov ``file`` name that records ``unit_path``.

    ``root`` is the optional project root (absolute or relative) the compile
    ran under, used to resolve absolute gcov names when the document records
    no ``current_working_directory``. Refusal reasons: ``no_match`` and
    ``ambiguous_match``; both carry the unit path.
    """
    unit = _normalized_relative(unit_path)
    if not unit:
        raise GcovFileMapError(
            "the analysis-model unit path is empty", reason="no_match", unit=unit_path
        )
    rooted = _normalized_relative(root) if root is not None else ""

    matches: list[str] = []
    for gcov_file in document.files:
        name = gcov_file.file
        normalized = _normalized_relative(name)
        if not normalized:
            continue
        if _is_absolute(name):
            tail = _tail_under_working_directory(name, document.current_working_directory)
            under_root = rooted and f"{rooted}/{unit}" == normalized
            if (tail is not None and tail == unit) or under_root:
                matches.append(name)
        elif normalized == unit:
            matches.append(name)

    if len(matches) == 1:
        return matches[0]
    if len(matches) > 1:
        listed = ", ".join(sorted(matches))
        raise GcovFileMapError(
            f"unit path '{unit}' matches {len(matches)} gcov file names ({listed}); "
            "the records cannot be told apart, so none is selected",
            reason="ambiguous_match",
            unit=unit_path,
        )
    base = unit.rsplit("/", 1)[-1]
    basename_matches = sorted(
        {
            gcov_file.file
            for gcov_file in document.files
            if _normalized_relative(gcov_file.file).rsplit("/", 1)[-1] == base
        }
    )
    if basename_matches:
        listed = ", ".join(basename_matches)
        raise GcovFileMapError(
            f"no gcov file records unit path '{unit}'; files sharing its basename "
            f"({listed}) are recorded under other paths and are never guessed",
            reason="no_match",
            unit=unit_path,
        )
    raise GcovFileMapError(
        f"no gcov file records unit path '{unit}'", reason="no_match", unit=unit_path
    )

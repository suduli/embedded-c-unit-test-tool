# implements: TOOL-UIX-360
"""Every error the window shows names what happened, why, and one next step."""

from __future__ import annotations

import importlib
import pkgutil
from pathlib import Path

import pytest

import ectt
from ectt.cli.errors import ERROR_FIELDS_ENV
from ectt.core.errors import EcttError
from ectt.gui import engine, errors


def _error_classes() -> list[type[EcttError]]:
    for package in pkgutil.iter_modules(ectt.__path__):
        if package.ispkg:
            try:
                importlib.import_module(f"ectt.{package.name}.errors")
            except ModuleNotFoundError as exc:
                if exc.name != f"ectt.{package.name}.errors":
                    raise
    found, todo = [], [EcttError]
    while todo:
        cls = todo.pop()
        todo += cls.__subclasses__()
        if cls.__module__.startswith("ectt."):
            found.append(cls)
    return sorted(set(found), key=lambda cls: (cls.__module__, cls.__name__))


@pytest.mark.parametrize("cls", _error_classes(), ids=lambda cls: cls.__name__)
def test_every_engine_error_names_what_why_and_a_next_step(cls: type[EcttError]) -> None:
    fields = {"category": cls.category, "reason": "some_reason", "message": "the thing broke", "path": "a b/x.c"}
    shown = errors.explain_fields(fields)
    what, why, step = shown.split("\n")
    assert what == errors.text_for(f"gui.error.what.{cls.category}")
    assert "the thing broke" in why and "some_reason" in why and "a b/x.c" in why
    assert step.startswith("Next: ") and len(step) > len("Next: ")


def test_a_refusal_from_the_engine_is_explained(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.delenv(ERROR_FIELDS_ENV, raising=False)
    result = engine.call(["project-show", "--root", str(tmp_path / "nowhere")])
    assert not result.ok
    assert len(result.error.split("\n")) == 3 and "Next: " in result.error
    assert "ectt: error" not in result.error
    assert ERROR_FIELDS_ENV not in __import__("os").environ


def test_a_traceback_is_never_shown() -> None:
    reading = errors.ErrorReader()
    lines = ["working", "Traceback (most recent call last):", '  File "x.py", line 1, in <module>', "KeyError: 'boom'"]
    assert [line for line in (reading.feed(raw) for raw in lines) if line is not None] == ["working"]
    shown = reading.finish()
    assert "Traceback" not in shown and "x.py" not in shown and "boom" in shown and "Next: " in shown


def test_an_error_without_fields_is_still_explained() -> None:
    reading = errors.ErrorReader()
    assert reading.feed("ectt: error: [Errno 2] No such file") is None
    shown = reading.finish()
    assert "No such file" in shown and "Next: " in shown and reading.finish() == ""


@pytest.mark.parametrize("code", [0, 1, 2, 10, 11, -1])
def test_how_a_command_ended_is_said_in_words(code: int) -> None:
    assert not any(char.isdigit() for char in errors.ended(code))


def test_an_unknown_category_is_explained_as_internal() -> None:
    shown = errors.explain_fields({"category": "something_new", "message": "x"})
    assert shown.startswith(errors.text_for("gui.error.what.internal"))


def test_a_command_with_its_own_runner_gives_the_fields_too(monkeypatch: pytest.MonkeyPatch) -> None:
    from io import StringIO

    from ectt.cli.errors import CliError, print_error

    monkeypatch.setenv(ERROR_FIELDS_ENV, "1")
    stream = StringIO()
    print_error(CliError("no such thing"), stream)
    assert errors.explain(stream.getvalue()).startswith(errors.text_for("gui.error.what.cli"))


def test_output_after_a_traceback_is_not_swallowed() -> None:
    # The Operations console merges both streams: a warning on stderr must not hide the result after it.
    reader = errors.ErrorReader()
    said = ["Traceback (most recent call last):", '  File "a.py", line 1, in f', "    f()", "OSError: gone", "{", "}"]

    assert [kept for line in said if (kept := reader.feed(line)) is not None] == ["{", "}"]
    assert "OSError: gone" in reader.finish()

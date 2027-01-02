# implements: TOOL-CIC-010, TOOL-UIX-010
"""One catalogue publishes the engine operations, with their arguments.

The coverage-run and cbt-* operations registered through their own
catalogue extensions; they are now registered in ``default_catalogue`` with
their command-line arguments as data, so one catalogue is the single
capability surface and the generated parser gives every operation its own
arguments. The names, the arguments and the defaults are unchanged.
"""

from __future__ import annotations

import pytest

from ectt.api.catalogue import Argument, Catalogue, Operation, default_catalogue
from ectt.cli.commands import COMMAND_NAMES, build_cbt_parser
from ectt.cli.coverage_run import COVERAGE_RUN_COMMAND, build_coverage_parser
from ectt.cli.generator import build_parser

ENGINE_OPERATIONS = (
    "cbt-impact",
    "cbt-minimize-suite",
    "cbt-subset-run",
    "cbt-compare-runs",
    "host-run",
    COVERAGE_RUN_COMMAND,
)


def test_one_catalogue_publishes_every_engine_operation() -> None:
    """verifies: TOOL-UIX-010 — one capability list, no second one."""
    catalogue = default_catalogue()
    for name in ENGINE_OPERATIONS:
        assert catalogue.has(name), name
    # The cbt commands' own name list and the catalogue agree.
    for name in COMMAND_NAMES:
        assert catalogue.has(name), name
    assert catalogue.names() == sorted(catalogue.names())
    assert "operation.cancel" in catalogue.names()


def test_every_published_operation_has_a_summary_and_a_cli_equivalent() -> None:
    """verifies: TOOL-CIC-010"""
    for name in default_catalogue().names():
        operation = default_catalogue().get(name)
        assert operation.summary.strip()
        assert operation.cli_equivalent.strip()


def test_the_engine_operations_declare_their_arguments() -> None:
    """verifies: TOOL-CIC-010 — the arguments are data in the catalogue."""
    catalogue = default_catalogue()
    impact = catalogue.get("cbt-impact")
    assert [argument.name for argument in impact.arguments] == ["--diff", "--extents"]
    assert all(argument.required for argument in impact.arguments)
    subset = catalogue.get("cbt-subset-run")
    timeout = next(a for a in subset.arguments if a.name == "--timeout")
    assert timeout.kind == "float" and timeout.default == 30.0
    coverage = catalogue.get(COVERAGE_RUN_COMMAND)
    assert [argument.name for argument in coverage.arguments] == [
        "--config",
        "--source",
        "--gcov",
        "--analysis",
        "--root",
        "--version-text",
        "--probe-evidence",
        "--html",
    ]


def test_an_argument_spec_is_refused_when_it_is_malformed() -> None:
    """verifies: TOOL-CIC-010 — the catalogue validates its own data."""
    from ectt.api.errors import ApiError

    with pytest.raises(ApiError):
        Argument("diff")
    with pytest.raises(ApiError):
        Argument("--diff", kind="path")


def test_each_command_still_parses_as_before() -> None:
    """verifies: TOOL-CIC-010 — the cbt commands' own parser is unchanged."""
    parser = build_cbt_parser()
    namespace = parser.parse_args(
        [
            "cbt-subset-run",
            "--record",
            "r.json",
            "--root",
            ".",
            "--current",
            "{}",
            "--select",
            "a,b",
            "--run-label",
            "label",
        ]
    )
    assert namespace.operation == "cbt-subset-run"
    assert namespace.record == "r.json"
    assert namespace.select == "a,b"
    assert namespace.timeout == 30.0
    assert namespace.argv_prefix is None


def test_the_coverage_command_still_parses_as_before() -> None:
    """verifies: TOOL-CIC-010"""
    parser = build_coverage_parser()
    namespace = parser.parse_args(["coverage-run", "--config", "gcc", "--source", "u.c"])
    assert namespace.operation == "coverage-run"
    assert namespace.config == "gcc"
    assert namespace.source == "u.c"
    assert namespace.gcov is None and namespace.html is None


def test_the_generated_parser_gives_the_same_arguments_as_the_own_parsers() -> None:
    """verifies: TOOL-CIC-010, DSN-CLI-010 — one spec, two parsers."""
    generated = build_parser(default_catalogue())
    own = build_cbt_parser()
    argv = [
        "cbt-compare-runs",
        "--baseline",
        "{}",
        "--current",
        "{}",
        "--coverage-baseline",
        '{"statements": {"covered": 1}}',
    ]
    from_generated = generated.parse_args(argv)
    from_own = own.parse_args(argv)
    for name, value in vars(from_own).items():
        assert getattr(from_generated, name) == value


def test_a_missing_required_argument_is_still_a_usage_error() -> None:
    """verifies: TOOL-CIC-010"""
    parser = build_cbt_parser()
    with pytest.raises(SystemExit) as excinfo:
        parser.parse_args(["cbt-impact", "--diff", "d.json"])
    assert excinfo.value.code == 2


def test_a_catalogue_without_the_operations_keeps_its_own_surface() -> None:
    """verifies: TOOL-UIX-010 — a custom catalogue publishes only what it names."""
    catalogue = Catalogue()
    catalogue.register(Operation(name="only.op", summary="only", cli_equivalent="ectt only"))
    parser = build_parser(catalogue)
    assert parser.parse_args(["only.op"]).operation == "only.op"
    with pytest.raises(SystemExit):
        parser.parse_args(["cbt-impact"])

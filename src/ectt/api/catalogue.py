"""Operation catalogue for the ectt engine API (WP-API-01).

One catalogue is the single capability surface (SDD-002 §9.3): the CLI is
generated from the same catalogue the API publishes (DSN-CLI-010), so a
capability cannot become GUI-only by omission. Every catalogue operation
carries a non-empty ``cli_equivalent`` string, which is what the CLI/GUI
round-trip guarantee (TOOL-UIX-330, WP-API-03) falls out of.

Only protocol-level operations that the recorded design already names are
registered here; engine operations (environment build, run, report ...) are
added by their owning packages as they land.

Since the 2026-11-29 overnight run the engine operations are registered here
too, with their command-line arguments as data (``Operation.arguments``), so
that one catalogue is the single capability surface and the generated parser
can give every operation its own arguments instead of a hand-written parser
per command.

Satisfies: TOOL-UIX-010, TOOL-UIX-020, TOOL-PLG-060.
Design: SDD-002 §9.2/§9.3.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from ectt.api.errors import ApiError
from ectt.core.text import message as text_for

__all__ = [
    "BOOTSTRAP_VERSION",
    "INTERFACE_VERSION",
    "SUPPORTED_INTERFACE_VERSIONS",
    "Argument",
    "Catalogue",
    "Operation",
    "default_catalogue",
]

#: Exact interface version this build publishes (SDD-002 §3: every seam
#: carries an explicit version).
INTERFACE_VERSION = "1.0"

#: Versions this build can negotiate (SDD-002 §9.2: hello selects an exact
#: common version from the client's offered list).
SUPPORTED_INTERFACE_VERSIONS: tuple[str, ...] = (INTERFACE_VERSION,)

#: Fixed bootstrap envelope version (SDD-002 §9.2).
BOOTSTRAP_VERSION = "1"


@dataclass(frozen=True)
class Argument:
    """One command-line argument of a catalogue operation.

    The catalogue carries the argument as data, so the generated parser and
    the operation's own parser cannot drift: both read this spec. ``kind`` is
    the value type (``"str"``, ``"int"``, ``"float"``, or ``"flag"`` for an option
    that takes no value); ``required`` marks an
    argument the operation cannot run without; ``default`` is the value the
    argument takes when it is not given (``None`` for the usual case).
    """

    name: str
    required: bool = False
    kind: str = "str"
    help: str = ""
    default: Any = None

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not self.name.startswith("--"):
            raise ApiError(
                f"argument name must start with '--': {self.name!r}", reason="invalid_argument"
            )
        if self.kind not in ("str", "int", "float", "flag"):
            raise ApiError(
                f"argument '{self.name}' has an unknown kind: {self.kind!r}",
                reason="invalid_argument",
            )


@dataclass(frozen=True)
class Operation:
    """One entry of the engine operation catalogue.

    ``cli_equivalent`` is the CLI invocation that performs the same operation;
    it is what makes a capability impossible to become GUI-only (TOOL-UIX-010).
    ``arguments`` are the operation's command-line arguments (empty for the
    protocol-level operations, whose invocation is a target id).
    """

    name: str
    summary: str
    cli_equivalent: str
    since_version: str = INTERFACE_VERSION
    cancellable: bool = False
    arguments: tuple[Argument, ...] = ()


class Catalogue:
    """Registry of the engine's operations.

    Duplicate names are refused: two entries with the same ``name`` would give
    front-ends and the generated CLI divergent views of one capability.
    """

    def __init__(self) -> None:
        self._operations: dict[str, Operation] = {}

    def register(self, operation: Operation) -> None:
        """Add ``operation`` to the catalogue, refusing duplicate names."""
        if operation.name in self._operations:
            raise ApiError(
                f"operation already registered: {operation.name}",
                reason="duplicate_operation",
            )
        self._operations[operation.name] = operation

    def get(self, name: str) -> Operation:
        """Return the operation registered under ``name``."""
        try:
            return self._operations[name]
        except KeyError:
            raise ApiError(
                f"unknown operation: {name}",
                reason="unknown_operation",
            ) from None

    def has(self, name: str) -> bool:
        """Return whether ``name`` is a registered operation."""
        return name in self._operations

    def names(self) -> list[str]:
        """Return all registered operation names, sorted for determinism."""
        return sorted(self._operations)

    def cli_equivalent_for(self, name: str) -> str:
        """Return the CLI invocation equivalent to operation ``name``."""
        return self.get(name).cli_equivalent


#: The engine operations the CLI reaches, with their arguments as data. The
#: names, the arguments and the defaults are the ones the commands have always
#: accepted; folding them here publishes them like every other operation.
_CBT_IMPACT_ARGUMENTS = (
    Argument("--diff", required=True, help=text_for("cli.arg.cbt_impact.diff")),
    Argument("--extents", required=True, help=text_for("cli.arg.cbt_impact.extents")),
)

_CBT_MINIMIZE_ARGUMENTS = (
    Argument("--coverage", required=True, help=text_for("cli.arg.cbt_minimize.coverage")),
)

_CBT_SUBSET_ARGUMENTS = (
    Argument("--record", required=True, help=text_for("cli.arg.cbt_subset.record")),
    Argument("--root", required=True, help=text_for("cli.arg.cbt_subset.root")),
    Argument("--current", required=True, help=text_for("cli.arg.cbt_subset.current")),
    Argument("--select", required=True, help=text_for("cli.arg.cbt_subset.select")),
    Argument("--run-label", required=True, help=text_for("cli.arg.cbt_subset.run_label")),
    Argument("--timeout", kind="float", default=30.0, help=text_for("cli.arg.cbt_subset.timeout")),
    Argument("--argv-prefix", help=text_for("cli.arg.cbt_subset.argv_prefix")),
)

_CBT_COMPARE_ARGUMENTS = (
    Argument("--baseline", required=True, help=text_for("cli.arg.cbt_compare.baseline")),
    Argument("--current", required=True, help=text_for("cli.arg.cbt_compare.baseline")),
    Argument("--coverage-baseline", help=text_for("cli.arg.cbt_compare.coverage_baseline")),
    Argument("--coverage-current", help=text_for("cli.arg.cbt_compare.coverage_current")),
)

_HOST_RUN_ARGUMENTS = (
    Argument("--profile", required=True, help=text_for("cli.arg.host_run.profile")),
    Argument("--host-plan", required=True, help=text_for("cli.arg.host_run.host_plan")),
    Argument("--target-plan", required=True, help=text_for("cli.arg.host_run.host_plan")),
    Argument("--record", required=True, help=text_for("cli.arg.cbt_subset.record")),
    Argument("--root", required=True, help=text_for("cli.arg.cbt_subset.root")),
    Argument("--current", required=True, help=text_for("cli.arg.cbt_subset.current")),
    Argument("--run-label", required=True, help=text_for("cli.arg.cbt_subset.run_label")),
    Argument("--timeout", kind="float", default=30.0, help=text_for("cli.arg.cbt_subset.timeout")),
    Argument("--argv-prefix", help=text_for("cli.arg.cbt_subset.argv_prefix")),
)

_COVERAGE_RUN_ARGUMENTS = (
    Argument("--config", required=True, help=text_for("cli.arg.coverage_run.config")),
    Argument("--source", required=True, help=text_for("cli.arg.coverage_run.source")),
    Argument("--gcov", help=text_for("cli.arg.coverage_run.gcov")),
    Argument("--analysis", help=text_for("cli.arg.coverage_run.analysis")),
    Argument("--root", help=text_for("cli.arg.coverage_run.root")),
    Argument("--version-text", help=text_for("cli.arg.coverage_run.version_text")),
    Argument("--probe-evidence", help=text_for("cli.arg.coverage_run.probe_evidence")),
    Argument(
        "--html",
        help=text_for("cli.arg.coverage_run.html"),
    ),
)

_GENERATE_HARNESS_ARGUMENTS = (
    Argument("--analysis", required=True, help=text_for("cli.arg.generate_harness.analysis")),
    Argument("--unit", required=True, help=text_for("cli.arg.coverage_run.source")),
    Argument("--output", required=True, help=text_for("cli.arg.generate_harness.output")),
    Argument(
        "--stubs",
        help=text_for("cli.arg.generate_harness.stubs"),
    ),
    Argument("--headers", help=text_for("cli.arg.generate_harness.headers")),
    Argument("--test-cases", help=text_for("cli.arg.generate_harness.test_cases")),
    Argument("--expose-statics", kind="flag", help=text_for("cli.arg.generate_harness.expose_statics")),
    Argument("--reuse-stubs", kind="flag", help=text_for("cli.arg.generate_harness.reuse_stubs")),
)


_BUILD_RUN_ARGUMENTS = (
    Argument("--coverage", kind="flag", help=text_for("cli.arg.build_run.coverage")),
    Argument("--root", required=True, help=text_for("cli.arg.analyze.root")),
    Argument("--unit", required=True, help=text_for("cli.arg.build_run.unit")),
    Argument("--harness", required=True, help=text_for("cli.arg.build_run.harness")),
    Argument("--output", required=True, help=text_for("cli.arg.build_run.output")),
    Argument("--sources", help=text_for("cli.arg.build_run.sources")),
    Argument("--test-cases", help=text_for("cli.arg.build_run.test_cases")),
    Argument("--cflags", help=text_for("cli.arg.build_run.cflags")),
    Argument("--timeout", kind="float", default=30.0, help=text_for("cli.arg.cbt_subset.timeout")),
    Argument("--select", help=text_for("cli.arg.build_run.select")),
    Argument("--progress", kind="flag", help=text_for("cli.arg.build_run.progress")),
    Argument("--sanitize", help=text_for("cli.arg.build_run.sanitize")),
)

_DEBUG_PREPARE_ARGUMENTS = (
    Argument("--root", required=True, help=text_for("cli.arg.analyze.root")),
    Argument("--unit", required=True, help=text_for("cli.arg.build_run.unit")),
    Argument("--harness", required=True, help=text_for("cli.arg.build_run.harness")),
    Argument("--output", required=True, help=text_for("cli.arg.debug_prepare.output")),
    Argument("--test", required=True, help=text_for("cli.arg.debug_prepare.test")),
    Argument("--sources", help=text_for("cli.arg.build_run.sources")),
    Argument("--test-cases", help=text_for("cli.arg.build_run.test_cases")),
    Argument("--cflags", help=text_for("cli.arg.build_run.cflags")),
    Argument("--function", help=text_for("cli.arg.debug_prepare.function")),
    Argument("--debugger", help=text_for("cli.arg.debug_prepare.debugger")),
)

_PROJECT_TREE_ARGUMENTS = (
    Argument("--root", required=True, help=text_for("cli.arg.project_check.root")),
    Argument("--analysis", help=text_for("cli.arg.tree.analysis")),
    Argument("--node", help=text_for("cli.arg.tree.node")),
    Argument("--match", help=text_for("cli.arg.tree.match")),
    Argument("--status", help=text_for("cli.arg.tree.status")),
    Argument("--coverage-below", kind="float", help=text_for("cli.arg.tree.coverage_below")),
)

_TRACE_MATRIX_ARGUMENTS = (
    Argument("--root", required=True, help=text_for("cli.arg.project_check.root")),
    Argument("--requirements", help=text_for("cli.arg.trace.requirements")),
    Argument("--analysis", help=text_for("cli.arg.tree.analysis")),
)

_COVERAGE_ANNOTATE_ARGUMENTS = (
    Argument("--root", required=True, help=text_for("cli.arg.project_check.root")),
    Argument("--environment", required=True, help=text_for("cli.arg.coverage_annotate.environment")),
    Argument("--unit", required=True, help=text_for("cli.arg.coverage_annotate.unit")),
)

_REPORT_GENERATE_ARGUMENTS = (
    Argument("--root", required=True, help=text_for("cli.arg.project_check.root")),
    Argument("--environment", required=True, help=text_for("cli.arg.report_generate.environment")),
    Argument("--kind", required=True, help=text_for("cli.arg.report_generate.kind")),
    Argument("--unit", help=text_for("cli.arg.report_generate.unit")),
)

_JUSTIFICATION_ADD_ARGUMENTS = (
    Argument("--root", required=True, help=text_for("cli.arg.project_check.root")),
    Argument("--environment", required=True, help=text_for("cli.arg.coverage_annotate.environment")),
    Argument("--unit", required=True, help=text_for("cli.arg.coverage_annotate.unit")),
    Argument("--line", required=True, help=text_for("cli.arg.justification.line")),
    Argument("--author", required=True, help=text_for("cli.arg.justification.author")),
    Argument("--date", required=True, help=text_for("cli.arg.justification.date")),
    Argument("--rationale", required=True, help=text_for("cli.arg.justification.rationale")),
    Argument("--condition", help=text_for("cli.arg.justification.condition")),
    Argument("--expression", help=text_for("cli.arg.justification.expression")),
    Argument("--analysis", help=text_for("cli.arg.justification.analysis")),
)

_ANALYZE_ARGUMENTS = (
    Argument("--compdb", help=text_for("cli.arg.analyze.compdb")),
    Argument("--root", required=True, help=text_for("cli.arg.analyze.root")),
    Argument("--output", required=True, help=text_for("cli.arg.analyze.output")),
    Argument("--system-headers-from", help=text_for("cli.arg.analyze.system_headers_from")),
)

_PROJECT_CHECK_ARGUMENTS = (
    Argument("--root", required=True, help=text_for("cli.arg.project_check.root")),
)


_PROJECT_CREATE_ARGUMENTS = (
    Argument("--root", required=True, help=text_for("cli.arg.project_create.root")),
    Argument("--name", help=text_for("cli.arg.project_create.name")),
    Argument("--source-roots", help=text_for("cli.arg.project_create.source_roots")),
    Argument("--output-root", help=text_for("cli.arg.project_create.output_root")),
)

_ENVIRONMENT_ROOT = Argument("--root", required=True, help=text_for("cli.arg.environment.root"))
_ENVIRONMENT_NAME = Argument("--name", required=True, help=text_for("cli.arg.environment.name"))
_ENVIRONMENT_DEFINITION = (
    Argument("--toolchain", required=True, help=text_for("cli.arg.environment.toolchain")),
    Argument("--target", required=True, help=text_for("cli.arg.environment.target")),
    Argument("--framework", required=True, help=text_for("cli.arg.environment.framework")),
    Argument("--coverage", help=text_for("cli.arg.environment.coverage")),
    Argument("--scope", help=text_for("cli.arg.environment.scope")),
    Argument("--sources", help=text_for("cli.arg.environment.sources")),
    Argument("--sanitize", kind="flag", help=text_for("cli.arg.environment.sanitize")),
)
_ENVIRONMENT_CREATE_ARGUMENTS = (_ENVIRONMENT_ROOT, _ENVIRONMENT_NAME, *_ENVIRONMENT_DEFINITION)
_ENVIRONMENT_UPDATE_ARGUMENTS = (
    *_ENVIRONMENT_CREATE_ARGUMENTS,
    Argument("--discard-comments", kind="flag", help=text_for("cli.arg.environment.discard_comments")),
)
_ENVIRONMENT_DELETE_ARGUMENTS = (_ENVIRONMENT_ROOT, _ENVIRONMENT_NAME)
_ENVIRONMENT_LIST_ARGUMENTS = (
    _ENVIRONMENT_ROOT,
    Argument("--names", help=text_for("cli.arg.environment.names")),
)

_FUNCTION_LIST_ARGUMENTS = (
    Argument("--analysis", required=True, help=text_for("cli.arg.scope.analysis")),
    Argument("--root", required=True, help=text_for("cli.arg.analyze.root")),
)
_SCOPE_PREVIEW_ARGUMENTS = (
    Argument("--analysis", required=True, help=text_for("cli.arg.scope.analysis")),
    Argument("--members", required=True, help=text_for("cli.arg.scope.members")),
)
_SCOPE_CREATE_ARGUMENTS = (
    Argument("--root", required=True, help=text_for("cli.arg.scope.root")),
    Argument("--name", required=True, help=text_for("cli.arg.scope.name")),
    Argument("--members", required=True, help=text_for("cli.arg.scope.members")),
)
_SCOPE_LIST_ARGUMENTS = (Argument("--root", required=True, help=text_for("cli.arg.scope.root")),)

_TEST_CASE_FORM_ARGUMENTS = (
    Argument("--analysis", required=True, help=text_for("cli.arg.scope.analysis")),
    Argument("--unit", required=True, help=text_for("cli.arg.test_case.unit")),
    Argument("--function", required=True, help=text_for("cli.arg.test_case.function")),
)
_TEST_CASE_SHOW_ARGUMENTS = (
    Argument("--root", required=True, help=text_for("cli.arg.scope.root")),
    Argument("--file", help=text_for("cli.arg.test_case.file")),
    Argument("--unit", help=text_for("cli.arg.test_case.show_unit")),
)
_TEST_CASE_SAVE_ARGUMENTS = (
    Argument("--root", required=True, help=text_for("cli.arg.scope.root")),
    Argument("--file", required=True, help=text_for("cli.arg.test_case.file")),
    Argument("--edits", required=True, help=text_for("cli.arg.test_case.edits")),
    Argument("--digest", required=True, help=text_for("cli.arg.test_case.digest")),
    Argument("--remove", help=text_for("cli.arg.test_case.remove")),
    Argument("--discard-comments", kind="flag", help=text_for("cli.arg.test_case.discard_comments")),
)

_ARCHIVE_EXPORT_ARGUMENTS = (
    Argument("--root", required=True, help=text_for("cli.arg.archive_export.root")),
    Argument("--out", required=True, help=text_for("cli.arg.archive_export.out")),
    Argument("--results", help=text_for("cli.arg.archive_export.results")),
    Argument("--test-cases", help=text_for("cli.arg.archive_export.test_cases")),
    Argument("--coverage", help=text_for("cli.arg.archive_export.coverage")),
)

_ARCHIVE_VERIFY_ARGUMENTS = (
    Argument("--archive", required=True, help=text_for("cli.arg.archive_verify.archive")),
)


def default_catalogue() -> Catalogue:
    """Build the catalogue with the protocol-level operations of SDD-002 §9.2.

    The engine operations the CLI reaches are registered here as well, each
    with its command-line arguments, so that one catalogue is the single
    capability surface: a capability that is not here is unreachable from
    every front-end (TOOL-UIX-010), and one that is here parses with its own
    arguments (DSN-CLI-010).
    """
    catalogue = Catalogue()
    catalogue.register(
        Operation(
            name="operation.cancel",
            summary=text_for("cli.op.operation.cancel.summary"),
            cli_equivalent="ectt operation cancel --target-id <id>",
            cancellable=False,
        )
    )
    catalogue.register(
        Operation(
            name="cbt-impact",
            summary=text_for("cli.op.cbt-impact.summary"),
            cli_equivalent="ectt cbt-impact",
            arguments=_CBT_IMPACT_ARGUMENTS,
        )
    )
    catalogue.register(
        Operation(
            name="cbt-minimize-suite",
            summary=text_for("cli.op.cbt-minimize-suite.summary"),
            cli_equivalent="ectt cbt-minimize-suite",
            arguments=_CBT_MINIMIZE_ARGUMENTS,
        )
    )
    catalogue.register(
        Operation(
            name="cbt-subset-run",
            summary=text_for("cli.op.cbt-subset-run.summary"),
            cli_equivalent="ectt cbt-subset-run",
            arguments=_CBT_SUBSET_ARGUMENTS,
        )
    )
    catalogue.register(
        Operation(
            name="cbt-compare-runs",
            summary=text_for("cli.op.cbt-compare-runs.summary"),
            cli_equivalent="ectt cbt-compare-runs",
            arguments=_CBT_COMPARE_ARGUMENTS,
        )
    )
    catalogue.register(
        Operation(
            name="host-run",
            summary=text_for("cli.op.host-run.summary"),
            cli_equivalent="ectt host-run",
            arguments=_HOST_RUN_ARGUMENTS,
        )
    )
    catalogue.register(
        Operation(
            name="coverage-run",
            summary=text_for("cli.op.coverage-run.summary"),
            cli_equivalent="ectt coverage-run",
            arguments=_COVERAGE_RUN_ARGUMENTS,
        )
    )
    catalogue.register(
        Operation(
            name="generate-harness",
            summary=text_for("cli.op.generate-harness.summary"),
            cli_equivalent="ectt generate-harness",
            arguments=_GENERATE_HARNESS_ARGUMENTS,
        )
    )
    catalogue.register(
        Operation(
            name="build-run",
            summary=text_for("cli.op.build-run.summary"),
            cli_equivalent="ectt build-run",
            arguments=_BUILD_RUN_ARGUMENTS,
        )
    )
    catalogue.register(
        Operation(
            name="debug-prepare",
            summary=text_for("cli.op.debug-prepare.summary"),
            cli_equivalent="ectt debug-prepare",
            arguments=_DEBUG_PREPARE_ARGUMENTS,
        )
    )
    catalogue.register(
        Operation(
            name="project-check",
            summary=text_for("cli.op.project-check.summary"),
            cli_equivalent="ectt project-check",
            arguments=_PROJECT_CHECK_ARGUMENTS,
        )
    )
    for name, summary, arguments in (
        ("project-create", text_for("cli.op.project-create.summary"), _PROJECT_CREATE_ARGUMENTS),
        ("project-show", text_for("cli.op.project-show.summary"), _PROJECT_CHECK_ARGUMENTS),
        ("environment-create", text_for("cli.op.environment-create.summary"), _ENVIRONMENT_CREATE_ARGUMENTS),
        ("environment-update", text_for("cli.op.environment-update.summary"), _ENVIRONMENT_UPDATE_ARGUMENTS),
        ("environment-delete", text_for("cli.op.environment-delete.summary"), _ENVIRONMENT_DELETE_ARGUMENTS),
        ("environment-list", text_for("cli.op.environment-list.summary"), _ENVIRONMENT_LIST_ARGUMENTS),
        ("function-list", text_for("cli.op.function-list.summary"), _FUNCTION_LIST_ARGUMENTS),
        ("scope-preview", text_for("cli.op.scope-preview.summary"), _SCOPE_PREVIEW_ARGUMENTS),
        ("scope-create", text_for("cli.op.scope-create.summary"), _SCOPE_CREATE_ARGUMENTS),
        ("scope-list", text_for("cli.op.scope-list.summary"), _SCOPE_LIST_ARGUMENTS),
        ("project-tree", text_for("cli.op.project-tree.summary"), _PROJECT_TREE_ARGUMENTS),
        ("trace-matrix", text_for("cli.op.trace-matrix.summary"), _TRACE_MATRIX_ARGUMENTS),
        ("test-case-form", text_for("cli.op.test-case-form.summary"), _TEST_CASE_FORM_ARGUMENTS),
        ("test-case-show", text_for("cli.op.test-case-show.summary"), _TEST_CASE_SHOW_ARGUMENTS),
        ("test-case-save", text_for("cli.op.test-case-save.summary"), _TEST_CASE_SAVE_ARGUMENTS),
        ("coverage-annotate", text_for("cli.op.coverage-annotate.summary"), _COVERAGE_ANNOTATE_ARGUMENTS),
        ("report-generate", text_for("cli.op.report-generate.summary"), _REPORT_GENERATE_ARGUMENTS),
        ("justification-add", text_for("cli.op.justification-add.summary"), _JUSTIFICATION_ADD_ARGUMENTS),
    ):
        catalogue.register(
            Operation(name=name, summary=summary, cli_equivalent=f"ectt {name}", arguments=arguments)
        )
    catalogue.register(
        Operation(
            name="archive-export",
            summary=text_for("cli.op.archive-export.summary"),
            cli_equivalent="ectt archive-export",
            arguments=_ARCHIVE_EXPORT_ARGUMENTS,
        )
    )
    catalogue.register(
        Operation(
            name="archive-verify",
            summary=text_for("cli.op.archive-verify.summary"),
            cli_equivalent="ectt archive-verify",
            arguments=_ARCHIVE_VERIFY_ARGUMENTS,
        )
    )
    catalogue.register(
        Operation(
            name="version",
            summary=text_for("cli.op.version.summary"),
            cli_equivalent="ectt version",
        )
    )
    catalogue.register(
        Operation(
            name="compiler-check",
            summary=text_for("cli.op.compiler-check.summary"),
            cli_equivalent="ectt compiler-check",
        )
    )
    catalogue.register(
        Operation(
            name="environment-check",
            summary=text_for("cli.op.environment-check.summary"),
            cli_equivalent="ectt environment-check",
        )
    )
    catalogue.register(
        Operation(
            name="analyze",
            summary=text_for("cli.op.analyze.summary"),
            cli_equivalent="ectt analyze",
            arguments=_ANALYZE_ARGUMENTS,
        )
    )
    return catalogue

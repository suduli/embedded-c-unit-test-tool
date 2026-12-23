"""Externalised user-facing text (WP-CORE-07).

All user-facing text lives in a message catalog keyed by stable identifiers;
code never embeds user-facing strings. The default catalog is English-only —
no translation ships in v1.0 (TOOL-NFR-190) — but a translation is delivered
by supplying another catalog, never by editing code.

Satisfies: TOOL-NFR-190.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from ectt.core.errors import EcttError

__all__ = [
    "DEFAULT_CATALOG_NAME",
    "MessageCatalog",
    "TextFormatError",
    "UnknownMessageKeyError",
    "default_catalog",
    "message",
]

DEFAULT_CATALOG_NAME = "en"


class UnknownMessageKeyError(EcttError):
    """Raised when a message key is absent from the catalog."""

    category = "text"

    def __init__(self, message: str, *, reason: str = "unknown_message_key") -> None:
        super().__init__(message, reason=reason)


class TextFormatError(EcttError):
    """Raised when a message cannot be formatted with the supplied values."""

    category = "text"

    def __init__(self, message: str, *, reason: str = "text_format_error") -> None:
        super().__init__(message, reason=reason)


@dataclass(frozen=True)
class MessageCatalog:
    """A frozen catalog of user-facing messages keyed by stable identifiers."""

    name: str
    messages: dict[str, str]

    def __post_init__(self) -> None:
        if not self.name.strip():
            raise UnknownMessageKeyError("catalog name must be a non-empty string")
        for key, text in self.messages.items():
            if not isinstance(key, str) or not key.strip():
                raise UnknownMessageKeyError("message keys must be non-empty strings")
            if not isinstance(text, str) or not text.strip():
                raise UnknownMessageKeyError(
                    f"message '{key}' must carry non-empty text"
                )

    def message(self, key: str, **values: Any) -> str:
        """The catalog text for ``key``, formatted with ``values``."""
        try:
            template = self.messages[key]
        except KeyError:
            raise UnknownMessageKeyError(
                f"message key '{key}' is not in catalog '{self.name}'"
            ) from None
        try:
            return template.format(**values)
        except (KeyError, IndexError) as exc:
            raise TextFormatError(
                f"message '{key}' needs a placeholder {exc} that was not supplied"
            ) from None

    def keys(self) -> tuple[str, ...]:
        """All message keys, ordered deterministically."""
        return tuple(sorted(self.messages))

    def to_dict(self) -> dict[str, str]:
        """Canonical, JSON-safe mapping (deterministic key order)."""
        return {key: self.messages[key] for key in sorted(self.messages)}


_DEFAULT_MESSAGES: dict[str, str] = field(default_factory=dict)

_DEFAULT_MESSAGES = {
    "bld.hostcoverage.tool_failed": "coverage tool failed: {exc}",
    "bld.hostcoverage.tool_exit": "coverage tool failed ({code}): {detail}",
    "bld.hostcoverage.invalid_version": "invalid GCC/gcov version output: {gcc} / {gcov}",
    "bld.hostcoverage.version_mismatch": "GCC/gcov version mismatch: {gcc} / {gcov}",
    "bld.hostcoverage.no_profiles": "no coverage profile data was emitted",
    "bld.hostcoverage.no_document": "gcov emitted no JSON document for {name}",
    "cli.build_run.coverage_needs_ascii": (
        "coverage needs a build folder with an ASCII-only path: neither the output folder nor the "
        "temporary folder has one"
    ),
    "cli.build_run.coverage_incomplete": "coverage not published: build or test execution incomplete",
    "cli.build_run.coverage_cleanup_failed": "coverage temporary directory cleanup failed: {exc}",
    "rep.html.run_completeness": "Run completeness: the partial flag describes whether the test run was incomplete; it does not describe coverage completeness.",
    "rep.html.no_tests": "No test results were supplied. Test execution status is unavailable in this report.",
    "rep.html.no_coverage": "No coverage evidence was supplied.",
    "rep.html.metric.lines": "Lines",
    "rep.html.metric.branches": "Branches",
    "rep.html.metric.functions": "Functions",
    "rep.html.not_applicable": "Not applicable",
    "rep.html.line_legend": "Line status: covered = executed; partial = executed with an unexecuted block; uncovered = not executed; justified = an accepted exclusion. MC/DC indicators describe separate independence evidence.",
    "rep.html.mcdc_legend": "MC/DC outcomes count conditions shown independently deciding a decision outcome. Shown / not shown / unknown describe independence evidence, not line execution or all observed values.",
    "rep.html.mcdc_line.incomplete": "MC/DC incomplete: {covered}/{total}",
    "rep.html.mcdc_line.complete": "MC/DC complete: {covered}/{total}",
    "rep.html.mcdc_line.unmeasured": "MC/DC unmeasured; recorded outcomes: {covered}/{total}",
    "cli.arg.build_run.coverage": "instrument the host run and collect fresh gcov JSON",
    "cli.arg.build_run.sanitize": "comma list of address and undefined; a sanitizer report fails the test",
    "app.title": "ECTT - Embedded-C Unit-Test Tool",
    "untrusted_project.warning": (
        "Warning: project '{project}' has not been opened with this tool "
        "before. Running it will execute user-supplied code ({kinds}). "
        "Review the project, then confirm to continue."
    ),
    "ingest.single_file.ok": "Ingested single source {source}.",
    "ingest.database.loaded": "Ingested {count} translation unit(s) from {path}.",
    "ingest.stale": "The ingested project model is stale; re-ingestion is required.",
    "build.plan.up_to_date": "{count} artifact(s) up to date.",
    "build.plan.rebuild": "{count} artifact(s) scheduled for recompilation.",
    "environment.first_run": "First run: verifying environment.",
    "environment.missing": "Missing: {subject}",
    "environment.unsupported": "Unsupported: {subject}",
    "config.not_data": (
        "Configuration value at '{key_path}' is not data; configuration is "
        "data, not script."
    ),
    "harness.generated": "Harness for {uut} written to {output}.",
    "diagnostic.bundle.created": (
        "Diagnostic bundle written ({entries} documented entries)."
    ),
    # Command-line surface (ectt.cli and the operation catalogue).
    'cli.arg.verbosity.help': 'how much of its own log the tool prints to standard error: quiet, normal, verbose or debug (default normal, prints nothing)',
    'cli.arg.diagnostic_bundle.help': 'write a diagnostic bundle (version, options, log, command, exit status) to this file when the command ends',
    'cli.log.line': 'ectt: log: {line}',
    'cli.log.started': 'command started: {operation}',
    'cli.log.options': 'options: {names}',
    'cli.log.option_value': 'option {name} = {value}',
    'cli.log.inline_json': '<inline JSON, {size} characters>',
    'cli.log.failed': 'command failed: {detail}',
    'cli.log.finished': 'command finished: exit status {code}',
    'cli.bundle.write_failed': 'cannot write the diagnostic bundle {path}: {exc}',
    'cli.arg.generate_harness.expose_statics': 'include the unit source in the harness so tests can call its static functions (build-run then does not compile the unit again)',
    'cli.op.compiler-check.summary': 'report the host compilers found and their versions',
    'cli.op.environment-check.summary': 'check the toolchain and features this tool needs and report what is missing',
    'cli.arg.analyze.compdb': 'compile_commands.json to read',
    'cli.arg.analyze.root': 'project root; every source must be inside it',
    'cli.arg.analyze.output': 'directory outside the project to write analysis.json into',
    'cli.arg.analyze.system_headers_from': 'compiler to ask for its system header folders (it is run)',
    'cli.op.analyze.summary': 'analyse the C sources of a compilation database',
    'cli.op.version.summary': 'report tool, build and dependency versions',
    'cli.arg.archive_export.coverage': 'JSON file: list of {{unit, covered, total}}',
    'cli.arg.archive_export.out': 'archive record file to write',
    'cli.arg.archive_export.results': 'result set JSON file',
    'cli.arg.archive_export.root': 'project root directory (its manifest is the configuration)',
    'cli.arg.archive_export.test_cases': 'test cases YAML file',
    'cli.arg.archive_verify.archive': 'archive record file to check',
    'cli.archive.coverage_must_be_a_list': 'coverage must be a JSON list of objects',
    'cli.op.archive-export.summary': 'write a self-contained record of one verification run',
    'cli.op.archive-verify.summary': 'report whether this tool version can reproduce a record',
    'cli.arg.project_create.root': 'directory to create the project in',
    'cli.arg.project_create.name': 'project name (default: the directory name)',
    'cli.arg.project_create.source_roots': 'JSON list of project-relative source directories',
    'cli.arg.project_create.output_root': 'project-relative output directory',
    'cli.op.project-create.summary': 'create a project that references user source in place',
    'cli.op.project-show.summary': 'show the manifest of a project',
    'cli.arg.environment.root': 'project root directory',
    'cli.arg.environment.name': 'environment name (starts with a letter, digit or _; then letters, digits, _ . -; at most 64)',
    'cli.arg.environment.discard_comments': 'overwrite a file that has YAML comments (the comments are lost)',
    'cli.arg.environment.toolchain': 'gcc, clang or msvc',
    'cli.arg.environment.target': 'host or embedded',
    'cli.arg.environment.framework': 'unity or cmocka',
    'cli.arg.environment.coverage': 'none, line, branch or mcdc (default none)',
    'cli.arg.environment.scope': 'test scope name (instead of --sources)',
    'cli.arg.environment.sources': 'JSON list of project-relative source files (instead of --scope)',
    'cli.arg.environment.names': 'JSON list of environment names to select; any unusable one refuses the whole selection',
    'cli.op.environment-create.summary': 'create an environment: sources or scope, toolchain, target, coverage, framework',
    'cli.op.environment-update.summary': 'replace the definition of an existing environment',
    'cli.op.environment-delete.summary': 'delete an environment file (its build outputs are left in place)',
    'cli.op.environment-list.summary': 'list the environments of a project, or select some by name',
    'cli.scope.invalid_member': 'scope member {member!r} is not a project-relative path',
    'cli.scope.duplicate_member': 'scope member {member!r} is listed twice (names differing only in case are the same file on some disks)',
    'cli.op.test-case-form.summary': 'the parameters, globals and return a case of a function can hold',
    'cli.op.test-case-show.summary': 'the test cases a .tests file holds',
    'cli.op.test-case-save.summary': 'add, change, copy or remove test cases in a .tests file',
    'cli.arg.test_case.unit': 'the unit, as the analysis names it',
    'cli.arg.test_case.function': 'the function under test',
    'cli.arg.test_case.file': 'a tests/**/*.tests file, relative to the project root',
    'cli.arg.test_case.show_unit': 'also list the ids the unit uses elsewhere; without --file, pick the unit\'s file',
    'cli.arg.test_case.edits': 'JSON list of edits, each with id, unit, function and the values to set (null removes)',
    'cli.arg.test_case.digest': 'the digest test-case-show gave, empty for a new file',
    'cli.arg.test_case.remove': 'JSON list of case ids to remove',
    'cli.arg.test_case.discard_comments': 'overwrite a file that has comments, which are lost',
    'cli.test_case.unknown_unit': 'the analysis has no unit {unit!r}',
    'cli.test_case.failed_unit': 'the analysis of {unit!r} failed, so its functions are not known',
    'cli.test_case.unknown_function': '{unit!r} has no function {function!r}',
    'cli.test_case.static_function': '{function!r} is static; only a harness with exposed statics can call it',
    'cli.test_case.not_a_file': '{file!r} is not a .tests file under the tests folder of the project',
    'cli.test_case.file_or_unit': 'give --file or --unit',
    'cli.test_case.must_be_a_list': '{option} must be a JSON list',
    'cli.test_case.invalid_edit': 'invalid edit: {why}',
    'cli.test_case.changed': '{file} changed since it was read; load it again, so that change is not overwritten',
    'cli.test_case.unreadable': 'cannot read {files}; repair it first, so no case id or file of the unit is used twice',
    'cli.test_case.not_storable': 'a value holds a character the file cannot keep as typed; nothing was saved',
    'cli.test_case.duplicate_id': 'test case id {case!r} is already used for this unit in {file}',
    'cli.arg.scope.analysis': 'analysis file written by analyze',
    'cli.arg.scope.members': 'JSON list of the units (as named in the analysis, or project-relative) forming the scope',
    'cli.arg.scope.root': 'project root directory',
    'cli.arg.scope.name': 'scope name (starts with a letter, digit or _; then letters, digits, _ . -; at most 64)',
    'cli.op.scope-preview.summary': 'show what a set of units would link, what needs a stub, and symbol conflicts',
    'cli.op.scope-create.summary': 'save a scope of two or more source files in the project',
    'cli.op.scope-list.summary': 'list the scopes of a project',
    'cli.arg.project_check.root': 'project root directory',
    'cli.op.project-check.summary': 'report stored references that no longer resolve',
    'cli.arg.cbt_compare.baseline': 'JSON object of test id -> outcome',
    'cli.arg.cbt_compare.coverage_baseline': 'JSON metric -> {{covered, total}} for the baseline',
    'cli.arg.cbt_compare.coverage_current': 'JSON metric -> {{covered, total}} for the current run',
    'cli.arg.cbt_impact.diff': 'JSON list of {{path, old_digest, new_digest, ranges}}',
    'cli.arg.cbt_impact.extents': 'JSON object of path -> {{function: [first, last]}}',
    'cli.arg.cbt_minimize.coverage': 'JSON object of test id -> list of constructs',
    'cli.arg.cbt_subset.argv_prefix': 'JSON list prepended to the executable (interpreter stubs)',
    'cli.arg.cbt_subset.current': 'JSON object of test id -> current content digest',
    'cli.arg.cbt_subset.record': 'path to the stored suite record JSON',
    'cli.arg.cbt_subset.root': 'project root the record was written against',
    'cli.arg.cbt_subset.run_label': 'single-token label naming this re-execution',
    'cli.arg.cbt_subset.select': 'comma-separated test ids to execute',
    'cli.arg.cbt_subset.timeout': 'per-test timeout in seconds',
    'cli.arg.coverage_run.analysis': "path to the analysis model JSON with the unit's decisions",
    'cli.arg.coverage_run.config': 'built-in toolchain configuration name (gcc, clang)',
    'cli.arg.coverage_run.gcov': 'path to a captured gcov JSON document (default: none)',
    'cli.arg.coverage_run.html': 'write the HTML report with the per-decision MC/DC detail to this path',
    'cli.arg.coverage_run.probe_evidence': 'path to a recorded ConditionLimitProbe JSON',
    'cli.arg.coverage_run.source': "the unit's path as the analysis model records it",
    'cli.arg.coverage_run.version_text': "captured '<compiler> --version' output (default: unknown)",
    'cli.arg.build_run.cflags': 'JSON list of extra compiler flags, for example ["-DNDEBUG", "-Iinclude"]',
    'cli.arg.build_run.harness': 'directory holding harness.c (and stubs.c) from generate-harness',
    'cli.arg.build_run.output': 'build directory outside the project',
    'cli.arg.build_run.sources': 'JSON list of further C sources to link, relative to the project root',
    'cli.arg.build_run.test_cases': 'the .tests file the harness was generated from',
    'cli.arg.build_run.unit': 'the unit under test, relative to the project root',
    'cli.arg.generate_harness.analysis': 'path to the analysis model JSON',
    'cli.arg.generate_harness.headers': 'JSON list of user headers that declare the stubbed types',
    'cli.arg.generate_harness.output': 'output root directory (confined, marked, regenerable)',
    'cli.arg.generate_harness.test_cases': "a .tests file whose cases are written into the harness",
    'cli.arg.generate_harness.stubs': 'JSON list of {{"name", "return_type", "parameters": [[type, name], ...]}} for external direct callees of the unit',
    'cli.arg.host_run.host_plan': 'JSON: {{case_digests, generated_code_digest, config}}',
    'cli.arg.host_run.profile': 'path to the stored host profile JSON',
    'cli.commands.coverage_entry_invalid': '--coverage[{test_id!r}] must be a JSON list of construct strings',
    'cli.commands.coverage_must_be_a_json': '--coverage must be a JSON object of test id -> list of constructs',
    'cli.commands.diff_must_be_a_json': '--diff must be a JSON list of {{path, old_digest, new_digest, ranges}}',
    'cli.commands.ectt_error_no_executor_for': 'ectt: error: no executor for operation: {operation}',
    'cli.commands.extent_invalid': '--extents: the lines of {name} in {path} are [{first}, {last}]; a range must be 1-based and not empty',
    'cli.commands.extents_must_be_a_json': '--extents must be a JSON object of path -> {{function: [first, last]}}',
    'gui.tab.project': 'Project',
    'gui.tab.operations': 'Operations',
    'gui.project.none': 'No project open. Create one or open an existing one.',
    'gui.project.open': 'Project {name} - {root}',
    'gui.project.created': 'Project created.',
    'gui.project.opened': 'Project opened.',
    'gui.project.new_project': 'New project...',
    'gui.project.open_project': 'Open project...',
    'gui.project.close_project': 'Close project',
    'gui.project.add_env': 'Add environment...',
    'gui.project.edit_env': 'Edit environment...',
    'gui.project.delete_env': 'Delete environment',
    'gui.project.check': 'Check selection',
    'gui.env.title': 'Environment',
    'gui.env.name': 'Name',
    'gui.env.sources': 'Source files (one per line)',
    'gui.env.sources_hint': 'src/adc.c',
    'gui.env.scope': 'Test scope (instead of source files)',
    'gui.env.toolchain': 'Compiler',
    'gui.env.target': 'Target',
    'gui.env.coverage': 'Coverage',
    'gui.env.framework': 'Test framework',
    'gui.env.list': 'Environments',
    'gui.env.unusable': '{name} (unusable: {problem})',
    'gui.env.saved': 'Environment {name} saved.',
    'gui.env.deleted': 'Environment {name} deleted; its build outputs were left in place.',
    'gui.env.selection_ok': 'Selection is usable: {names}',
    'gui.env.pick_usable': 'Pick a usable environment first.',
    'gui.env.confirm_delete': 'Delete environment {name}? Its build outputs are left in place.',
    'gui.tab.scope': 'Scope',
    'gui.scope.units': 'Units in the analysis',
    'gui.scope.preview': 'Dependency preview',
    'gui.scope.name': 'Scope name',
    'gui.scope.save': 'Save scope',
    'gui.scope.choose': 'Choose analysis...',
    'gui.scope.no_analysis': 'Choose an analysis file (written by the analyze command) to see its units.',
    'gui.scope.failed': 'Failed in the analysis and not offered: {units}.',
    'gui.scope.loaded': 'Analysis loaded: {count} unit(s).',
    'gui.scope.saved': 'Scope {name} saved.',
    'gui.tab.build': 'Build',
    'gui.tab.tree': 'Tree',
    'gui.cases.column.parameter': '{name}',
    'gui.cases.column.before': '{name} before',
    'gui.cases.column.return': 'returns',
    'gui.cases.column.after': '{name} after',
    'gui.cases.column.out': '{name} out',
    'gui.cases.typed': '{title} ({type})',
    'gui.cases.why.nested': 'a member or element; edit it in the .tests file',
    'gui.cases.why.composite': 'a structured value; edit it in the .tests file',
    'gui.cases.why.return': 'a value of this type cannot be checked',
    'gui.cases.why.unknown': 'not a parameter of the function now; blank it to drop it',
    'gui.cases.no_value': 'no value for {name}',
    'gui.cases.why.structured': 'the function takes a struct or union here, which a cell cannot give',
    'gui.cases.why.tolerance': 'a float result needs a tolerance; add it in the .tests file first',
    'gui.cases.cannot_add': 'New cases are not offered: the function takes a struct or union parameter.',
    'gui.cases.needs_analysis': 'Give an analysis file on the Tree tab to add cases: without it the inputs are unknown.',
    'gui.cases.reload': 'Reload',
    'gui.tab.cases': 'Test cases',
    'gui.tree.edit': 'Edit tests',
    'gui.cases.column.id': 'Id',
    'gui.cases.column.notes': 'Notes',
    'gui.cases.none': 'Choose a function or a test case on the Tree tab and press Edit tests.',
    'gui.cases.heading': 'Function being edited',
    'gui.cases.messages': 'Messages',
    'gui.cases.table': 'Test cases of the function',
    'gui.cases.title': '{function} in {unit} ({file})',
    'gui.cases.other_files': 'More cases of this unit are in: {files}',
    'gui.cases.add': 'Add',
    'gui.cases.copy': 'Copy',
    'gui.cases.remove': 'Remove',
    'gui.cases.save': 'Save',
    'gui.cases.lose_comments': '{file} has {count} comment(s), which saving removes. Save anyway?',
    'gui.cases.unsaved_title': 'Unsaved test cases',
    'gui.cases.unsaved': 'The changes to the cases of {function} in {file} are not saved.',
    'gui.tree.analysis': 'Analysis file (optional: adds functions, and is needed to generate a harness)',
    'gui.tree.cflags': 'Compiler flags for a run, as a JSON list (optional)',
    'gui.tree.match': 'Search by name',
    'gui.tree.below': 'Coverage below %',
    'gui.tree.status': 'Status',
    'gui.tree.any_status': 'any status',
    'gui.tree.label': 'Project tree',
    'gui.tree.details': 'Details of the selected node',
    'gui.tree.load': 'Load tree',
    'gui.tree.run': 'Run tests',
    'gui.tree.cancel': 'Cancel',
    'gui.tree.open': 'Open file',
    'gui.tree.report': 'Save report',
    'gui.tree.stale': 'stale',
    'gui.tree.no_data': 'no data',
    'gui.tree.no_project': 'Open a project on the Project tab first.',
    'gui.tree.nothing_selected': 'Select a node first.',
    'gui.tree.no_tests': 'This node has no tests to run.',
    'gui.tree.not_runnable': 'Only host GCC environments can be run here, not: {names}',
    'cli.arg.generate_harness.reuse_stubs': 'without --stubs, use the stubs this harness was last generated with',
    'cli.generate_harness.bad_stub_record': '{path} is not a readable record of stubs',
    'gui.tree.shared_test_file': '{unit}: {file} also holds cases of other units; keep one unit per file to run it here.',
    'gui.tree.stubs_needed': '{unit}: its cases program stubs. Generate the harness once with --stubs into {path}; the window can rebuild it after that.',
    'gui.tree.harness_kept': 'The harness was not generated again; building the one that is there.',
    'cli.arg.build_run.progress': 'report each test on stderr as it starts and ends, one JSON line each',
    'gui.tab.results': 'Results',
    'gui.tab.console': 'Console',
    'gui.tab.coverage': 'Coverage',
    'gui.coverage.environment': 'Environment',
    'gui.coverage.unit': 'Unit',
    'gui.coverage.none': 'Load a tree on the Tree tab, then choose an environment and a unit.',
    'gui.coverage.summary': 'Covered {covered} of {total} lines (a line is covered when it ran or part of it ran).',
    'gui.coverage.reason.no_coverage_data': 'No coverage was measured for this unit in this environment.',
    'gui.coverage.reason.stale': 'The coverage was measured before the source changed. Measure again to see line status.',
    'gui.coverage.reason.source_missing': 'The source file of this unit is missing, so its lines cannot be shown.',
    'gui.coverage.stale_note': 'Coverage measured before the source changed is left out.',
    'gui.coverage.no_answer': 'The engine gave no coverage answer for this unit.',
    'gui.coverage.column.line': 'Line',
    'gui.coverage.column.count': 'Count',
    'gui.coverage.column.status': 'Status',
    'gui.coverage.status.covered': 'covered',
    'gui.coverage.status.partial': 'partial (part of the line did not run)',
    'gui.coverage.status.uncovered': 'uncovered',
    'gui.coverage.status.justified': 'justified',
    'gui.coverage.open_report': 'Open HTML report…',
    'gui.coverage.choose_report': 'Choose an HTML report',
    'gui.coverage.report_filter': 'HTML report (*.html *.htm)',
    'gui.coverage.report_missing': '{path} was not found.',
    'gui.coverage.report_opened': '{path} was opened in the browser.',
    'gui.coverage.report_failed': '{path} could not be opened.',
    'gui.console.outcome': '# [{number}] {outcome}',
    'gui.console.exit': 'exit code {code}',
    'gui.console.cancelled': 'cancelled',
    'gui.console.failed_to_start': 'failed to start',
    'gui.console.raised': 'raised an error',
    'gui.console.crashed': 'crashed',
    'gui.console.none': 'Every command the window runs appears here, in order, as a line you can paste into a terminal.',
    'gui.results.failures_only': 'Failures, errors and timeouts only',
    'gui.results.none': 'Load a tree on the Tree tab to see its results.',
    'gui.results.summary': '{passed} passed, {fail} failed, {error} errors, {timeout} timed out, {not_run} not run',
    'gui.results.label': 'Test results',
    'gui.results.no_file': 'No file to open; the test reported: {reported}',
    'gui.results.column.test': 'Test',
    'gui.results.column.environment': 'Environment',
    'gui.results.column.unit': 'Unit',
    'gui.results.column.outcome': 'Outcome',
    'gui.results.column.assertion': 'Assertion',
    'gui.results.column.expected': 'Expected',
    'gui.results.column.actual': 'Actual',
    'gui.results.column.location': 'Location',
    'gui.tree.building': 'building',
    'gui.tree.progress': 'Unit {unit} of {units}: {done} of {total} tests done. {now}',
    'gui.tree.no_harness': '{unit}: no harness yet; give an analysis file so it can be generated.',
    'gui.tree.many_test_files': '{unit}: its cases are in several files ({files}); a run takes one.',
    'gui.tree.saved': 'Report saved to {path}',
    'gui.tree.finished': 'Run finished.',
    'gui.tree.cancelled': 'Run cancelled.',
    'gui.tree.column.name': 'Name',
    'gui.tree.column.pass': 'Pass',
    'gui.tree.column.fail': 'Fail',
    'gui.tree.column.error': 'Error',
    'gui.tree.column.timeout': 'Timeout',
    'gui.tree.column.not_run': 'Not run',
    'gui.tree.column.coverage': 'Lines',
    'gui.tree.column.branches': 'Branches',
    'gui.tree.column.functions': 'Functions',
    'gui.tree.column.stale': 'Stale',
    'gui.build.run': 'Build and run',
    'cli.op.project-tree.summary': 'Show the project tree with test status, coverage and staleness',
    'cli.op.coverage-annotate.summary': 'Show the per-line coverage status of one unit in one environment',
    'cli.arg.coverage_annotate.environment': 'the environment whose coverage is read',
    'cli.arg.coverage_annotate.unit': 'the unit, as the tree names it (a source path)',
    'cli.coverage_annotate.unknown_environment': 'there is no usable environment named {environment}',
    'cli.coverage_annotate.unknown_unit': '{unit} is not a unit of environment {environment}',
    'cli.arg.tree.analysis': 'analysis model; adds its functions and marks sources changed since analysis',
    'cli.arg.tree.node': 'report only this node, by its id',
    'cli.arg.tree.match': 'keep nodes whose name contains this text',
    'cli.arg.tree.status': 'keep nodes by status: pass, fail, error, timeout, not_run, stale or untested',
    'cli.arg.tree.coverage_below': 'keep nodes whose line coverage is below this percentage',
    'cli.arg.build_run.select': 'JSON list of the tests to run; all of them when omitted',
    'cli.build_run.unknown_test': 'the harness has no test named {names}',
    'cli.tree.unknown_status': 'unknown status {status}; use one of: {allowed}',
    'cli.tree.coverage_out_of_range': 'the coverage threshold must be between 0 and 100',
    'cli.tree.no_such_node': 'the tree has no node {node}',
    'gui.build.cancel': 'Cancel',
    'gui.build.table': 'Diagnostics',
    'gui.build.severity': 'Severity',
    'gui.build.location': 'Location',
    'gui.build.message': 'Message',
    'gui.build.source': 'Source',
    'gui.build.output': 'Compiler output',
    'gui.build.running': 'Building and running... {seconds} s',
    'gui.build.crashed': 'The build process stopped unexpectedly (exit code {code}).',
    'gui.build.cancelled': 'Cancelled.',
    'gui.build.refused': 'The build did not run (exit code {code}); see the output.',
    'gui.build.failed': 'Outcome: {outcome}. {count} diagnostic(s); select one to see the line.',
    'gui.build.done': 'Outcome: {outcome}. {count} diagnostic(s).',
    'gui.build.no_file': 'This message has no source location.',
    'gui.build.not_found': '{file} was not found.',
    'gui.build.too_large': '{file} is too large to show.',
    'gui.command.label': 'Command line',
    'gui.console.label': 'Console',
    'gui.exit': '[exit code {code}]',
    'gui.needs_pyside': 'ectt: the desktop application needs PySide6; install it with: pip install "ectt[gui]"',
    'gui.operations.label': 'Operations',
    'gui.run': 'Run',
    'gui.run.missing': 'Needs a value for: {names}',
    'gui.summary.none': 'Pick an operation on the left.',
    'gui.window.title': 'ECTT',
    'cli.commands.input_is_not_valid_json': 'input is not valid JSON: {exc}',
    'cli.compose.candidate_was_never_built_through': "candidate '{candidate_id}' was never built through the port",
    'cli.coverage_run.no_unit_in_the_analysis': "no unit '{unit_path}' in the analysis model at '{analysis_path}'",
    'cli.coverage_run.probe_evidence_is_malformed': '--probe-evidence is malformed: {exc}',
    'cli.coverage_run.probe_evidence_is_not_readable': '--probe-evidence is not readable JSON: {exc}',
    'cli.coverage_run.probe_evidence_must_be_a': '--probe-evidence must be a JSON object (ConditionLimitProbe)',
    'cli.coverage_run.source_does_not_name_an': '--source does not name an existing file: {source}',
    'cli.coverage_run.unknown_toolchain_configuration': 'unknown toolchain configuration: {config}',
    'cli.dispatch.handler_already_registered_for_operation': 'handler already registered for operation: {operation}',
    'cli.dispatch.no_operation_given': 'no operation given',
    'cli.dispatch.operation_is_published_in_the': 'operation is published in the catalogue but has no executor in this build: {operation}',
    'cli.error_line': 'ectt: error: {exc}',
    'cli.build_run.duplicate_test_name': 'used by both a hand-written test and a test case: {names}',
    'cli.build_run.test_cases_changed': 'the test cases differ from those in the harness ({names}); run generate-harness with --test-cases again',
    'cli.build_run.test_cases_edited': "the generated test cases in '{path}' were edited; restore them or generate the harness again in a new output root",
    'cli.build_run.test_cases_required': "'{path}' holds generated test cases; pass the .tests file with --test-cases",
    'cli.build_run.harness_defines_no_tests': "'{path}' defines no test; write void ectt_test_<name>(void) functions in its test-cases user region",
    'cli.build_run.must_be_a_json_list': '{option} must be a JSON list of non-empty strings',
    'cli.build_run.no_such_file': "'{path}' is not a file",
    'cli.build_run.timeout_must_be_positive': '--timeout must be greater than zero and at most 86400 seconds',
    'cli.build_run.build_failed_silently': 'the build failed without a message',
    'cli.generate_harness.each_stub_s_parameters_must': "each stub's parameters must be a list of [type, name] string pairs",
    'cli.generate_harness.each_stubs_entry_must_be': 'each --stubs entry must be a JSON object',
    'cli.generate_harness.headers_must_be_a_json': '--headers must be a JSON list of strings',
    'cli.generate_harness.is_not_valid_json': '{what} is not valid JSON: {exc}',
    'cli.generate_harness.stubs_must_be_a_json': '--stubs must be a JSON list',
    'cli.generate_harness.write_a_unit_s_harness': "Write a unit's harness and external stubs into an output root.",
    'cli.generator.non_interactive_cli_of_the': 'Non-interactive CLI of the ectt engine. Commands are generated from the engine operation catalogue (SDD-002 §9.3, DSN-CLI-010).',
    'cli.generator.print_the_catalogue_operation_names': 'print the catalogue operation names and exit',
    'cli.generator.session_id_of_the_targeted': 'session ID of the targeted operation',
    'cli.op.cbt-compare-runs.summary': 'compare a run against a baseline',
    'cli.op.cbt-impact.summary': 'map a source diff to the affected constructs',
    'cli.op.cbt-minimize-suite.summary': 'the loss-free minimized suite',
    'cli.op.cbt-subset-run.summary': 'execute the selected tests of a recorded suite',
    'cli.op.coverage-run.summary': 'plan and measure MC/DC-aware coverage for one unit',
    'cli.op.build-run.summary': "build a generated harness with the host GCC and run its tests",
    'cli.op.generate-harness.summary': "write a unit's harness and external stubs into an output root",
    'cli.op.host-run.summary': 'parity-gated, profile-labelled execution of a recorded suite',
    'cli.op.operation.cancel.summary': 'Request cancellation of a running operation by its session ID.',
    'cli.sharding.no_shard_reports_to_merge': 'no shard reports to merge',
    'cli.sharding.shard_count_must_be_a': 'shard count must be a positive integer, got {shard_count!r}',
    'cli.sharding.shard_reports_disagree_on_the': "shard reports disagree on the total for unit '{unit}': {known} vs {total}",
    'cli.sharding.test_appears_in_more_than': "test '{test_id}' appears in more than one shard report",
}


def default_catalog() -> MessageCatalog:
    """The shipped catalog (English-only; no translation in v1.0)."""
    return MessageCatalog(name=DEFAULT_CATALOG_NAME, messages=dict(_DEFAULT_MESSAGES))


def message(key: str, **values: Any) -> str:
    """The shipped catalogue's text for ``key``, formatted with ``values``."""
    return default_catalog().message(key, **values)

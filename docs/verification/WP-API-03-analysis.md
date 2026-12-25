# WP-API-03 — Analysis: CLI and GUI round-trip equivalence

Lane: BUILD (night run, chat 2) · 2026-11-18 · Worktree `wt-chat2`, branch `glm-night/chat2`, baseline `glm-night/20261117` (e2708f1).

## Acceptance criteria

RECON: no package-specific acceptance criterion is recorded in PLAN-001 §5.4 for WP-API-03.
Derived from the SRS-001 text (TOOL-UIX-330) and the recorded mechanism (SDD-001 §4.4 DSN-API-040:
"every API response carries the equivalent CLI invocation, which is what makes ... the round-trip
guarantee of TOOL-UIX-330 fall out of the design"; DSN-CLI-010: CLI and API publish one catalogue):

- **AC-1 (DSN-API-040):** every operational engine-API response carries a `cli_equivalent` string
  resolvable against the catalogue; the bootstrap hello is exempt (connection setup has no CLI
  command).
- **AC-2 (DSN-CLI-010):** the CLI and the engine API publish **exactly the same** operation set —
  the generated CLI command list equals the catalogue, and the catalogue is the API's (one source,
  no drift).
- **AC-3 (TOOL-UIX-330 engine leg):** for every catalogue operation, the `cli_equivalent` string
  parses to a command the CLI actually exposes (first token maps to a subcommand), so a state
  change made through the API is reachable from the CLI.
- **AC-4 (window leg):** what the graphical application saves equals what the command line writes for the same edit
  (see "Window leg" below; added 2026-12-26, issue #118, when the window existed).

## Implementation

- `src/ectt/api/roundtrip.py` — `cli_equivalent_for_response(op)` (AC-1: resolver with the hello
  exemption), `verify_cli_catalogue_identity(cli_names, catalogue)` (AC-2), `verify_cli_equivalent_reachable(cli_equivalent, cli_names)`
  (AC-3).
- `tests/api/test_roundtrip.py` — the AC checks.

## Requirement → implementation → test-evidence table

| Requirement | Implementation | Test evidence (`tests/api/`) |
|---|---|---|
| TOOL-UIX-330 (engine leg) + DSN-API-040/DSN-CLI-010 | `roundtrip.py` validators over the shared catalogue | `test_roundtrip.py::test_every_operational_response_can_carry_cli_equivalent`, `::test_hello_has_no_cli_equivalent`, `::test_cli_command_list_equals_catalogue`, `::test_every_cli_equivalent_parses_to_an_exposed_command`, `::test_error_envelope_cli_equivalent_round_trips` |

## Window leg (issue #118, 2026-12-26)

`tests/api/test_round_trip_gui.py` drives the window's widgets on one copy of a project and runs hand-written command
lines, in another process, on a second copy in a folder of the same name. After each step every project file outside
`build/` is compared byte for byte.

| Save surface of the window | Command | Compared |
|---|---|---|
| Project tab, new project | `project-create` | project files |
| Environment dialog: add (with and without sanitizers), change; delete | `environment-create`, `environment-update`, `environment-delete` | project files |
| Scope tab, save | `scope-create` | project files |
| Test cases tab: first case of a unit, edit, copy, add, remove, structured value | `test-case-save` | project files; a hand-made requirement link survives |
| The other way round: the window opens and edits what the commands wrote | `test-case-save` | project files |
| Tree tab, save report | `project-tree --node` | same data; bytes differ (below) |
| Tree tab, run | `generate-harness --reuse-stubs` | the generated harness folder |

The project the window saved then builds, runs and passes with `generate-harness` and `build-run`.

## Window-only, so the round trip does not hold

- **Saving C source** (C source tab, Save and Save as): the window writes the file itself; no operation writes source.
- **Making cases from ranges and boundary values** (Test cases tab): the window derives and counts the cases; no
  operation does. The cases are saved with `test-case-save`, so on the command line each one has to be written out.
- **The saved tree report** is the `project-tree` answer pretty-printed by the window; the command prints the same data
  on one line, so the two files are not byte-identical.
- Window layout and appearance settings are stored per user and have no command. They are not project data.

Neither side edits a case's requirement links; they are changed in the `.tests` file.

Not compared: `results.json` and the HTML coverage report (records of a run, not edits), saving over a `.tests` file
that has comments, and `--sources` given to the run. A later save surface (such as a justification or a stub editor) is
not covered until it is added to the test.

## Verification status

**PARTIAL**: the engine contract and the window leg are tested. TOOL-UIX-330 is not met in full while the items under
"Window-only" remain, and they are also gaps against TOOL-UIX-010.

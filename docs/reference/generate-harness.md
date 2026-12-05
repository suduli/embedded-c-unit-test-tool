# `generate-harness` — harness and stubs for one unit

Catalogue operation `generate-harness` (`ectt.api.catalogue`), command runner
`python -m ectt.cli.generate_harness` (`ectt.cli.generate_harness`), logic in
`ectt.gen.harness_run`. Lane A item A3, branch `glm-night/20261204-a`.

## Usage

```powershell
python -m ectt.cli.generate_harness generate-harness `
  --analysis build/model.json --unit uut.c --output build/gen `
  --stubs '[{"name":"ext_fn","return_type":"int","parameters":[["int","x"]]}]' `
  --headers '["uut.h"]'
```

| Argument | Required | Meaning |
|---|---|---|
| `--analysis` | yes | analysis model JSON (schema 1.x, `read_analysis_model`) |
| `--unit` | yes | the unit's path exactly as the model records it |
| `--output` | yes | output root; must not overlap the analysis directory |
| `--stubs` | no | JSON list of `{name, return_type, parameters: [[type, name], ...]}` |
| `--headers` | no | JSON list of user headers that declare the stubbed types |

## Output

- `<stem>/harness.c` — always, from the analysis model.
- `<stem>/stubs.c` — when `--stubs` is given.
- A deterministic JSON summary on stdout: `written`, `harness_regenerated`,
  `stubbed`, `unstubbed`.

The model records each call's classification but not the callee's prototype,
so stub signatures are supplied by the caller. A stub must name an external
direct callee of the unit; external callees without a supplied signature are
listed as `unstubbed`, never guessed.

## Overwrite policy

- Harness: the regeneration contract (`ectt.gen.regen`). An interface change is
  refused (`harness_regeneration_conflict`). A change outside the user regions is
  refused (`existing_edited_file`). User-region content is kept byte-for-byte.
- Stubs: written when absent or byte-identical. An existing file that differs is
  refused (`existing_edited_file`), never overwritten.
- Every check runs before the first write, so a refusal leaves the output root as it was.

## Exit codes

| Code | Meaning |
|---|---|
| 0 | success |
| 1 | tool error: unknown unit (`unknown_unit`), stub not an external callee (`stub_not_external`), invalid `--stubs` / `--headers` (`invalid_json`, `invalid_stub_spec`, `invalid_headers`), refused overwrite, regeneration conflict, unspellable function pointer |
| 2 | command-line usage error |

## Verification

- Tests: `tests/cli/test_generate_harness.py` (10 tests: happy path, byte-stable
  output, unknown unit, non-external stub, edited stub file, edit outside user
  regions, interface conflict, user-region survival, invalid spec, usage error).
  No compiler is needed.
- Compile check (manual, not in the test suite): the output of the command above
  for a unit with one external callee compiled in `gcc:14` (GCC 14.4.0,
  `--pull never`, `--network none`, a fresh scratch directory as the only mount):

      gcc -std=c99 -Wall -Wextra -Werror -I/w -c uut.c    -o uut.o     # UUT_OK
      gcc -std=c99 -Wall -Wextra -Werror -I/w -c stubs.c  -o stubs.o   # STUBS_OK
      gcc -std=c99 -Wall -Wextra -Werror -I/w -c harness.c -o harness.o # HARNESS_OK

  All three translation units compile with no diagnostic.

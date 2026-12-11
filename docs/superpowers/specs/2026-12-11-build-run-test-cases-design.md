# Design: run `.tests` cases with `build-run` (issue #434)

Approved by the owner on 2026-12-11 (relayed by the session that started this work).

## Commands

```
ectt generate-harness ... --test-cases calc.tests [--stubs JSON]
ectt build-run        ... --test-cases calc.tests
```

- `generate-harness` renders the cases: it alone has the analysis model and the
  stub signatures.
- `build-run` reads the same file for the current digests. It is required when
  the harness holds generated cases.

## What is rendered

| Field | Rendered |
|---|---|
| `inputs.parameters` | every parameter by name; missing or unknown is refused |
| `expected.return` | scalar: integer, `_Bool`, enum, float/double |
| `expected.comparison` | `return: {absolute: "..."}` only (float results) |
| `stubs` | as `StubSpec`; each stub must be in `--stubs` |

Refused by name, with the case id, before anything is written: `inputs.globals`,
`expected.globals`, `expected.out_parameters`, a composite return, any other
comparison, a `unit` other than `--unit`, a function the unit does not expose,
a value that is not a plain C expression, and the result types the generator
already refuses (typedef names such as `uint8_t` among them).

## Generated files

- `harness.c`: each case keeps its own `ectt_begin_test`/`ectt_end_test`. The
  generated section gains a marker per case (id, function, content digest), a
  callable wrapper per case, and a hash of itself.
- Regeneration replaces the section only while the hash still matches; a
  hand-edited section is refused, as other edits outside user regions are.
- When any case sets stub behaviour, `stubs.c` is the programmable form and
  `ectt_stubs.h` is written beside it. An unedited plain `stubs.c` is replaced.

## Running and digests

- The driver runs a case without its own begin/end; `ectt_test_<name>` tests
  work as before. A name used by both is refused.
- A case result carries the case's content digest; a hand-written test keeps the
  harness digest.
- If the file's cases (ids or digests) differ from the harness's, `build-run`
  refuses and says to run `generate-harness` again.
- A `digest` in the file that is missing or no longer matches the content does
  not stop the run: nothing refreshes digests on the command line, so refusing
  would block hand-written files. `generate-harness` lists those ids.

## Fix needed on the way

`render_uut_call_lines` writes `f(void)` for a call without arguments and
`void x = f();` for a `void` function. Neither compiles.

## Not in this change

Global values, output parameters, typedef and narrow integer results.

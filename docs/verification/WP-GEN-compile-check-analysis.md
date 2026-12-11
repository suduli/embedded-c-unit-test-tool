# WP-GEN — Compile, link and run check of the generated C

TOOL-STB-010/020/030/110, TOOL-HAR-040/060, TOOL-TCD-090; written 2026-11-29.
Package `ectt.gen`. Until now the generated C had only been parsed.

## Method

- Compiler: GCC 14.4.0, local image `gcc:14`
  (`sha256:6afe6f6b109b…`), never pulled, no network.
- Two representative units, written for this check and analysed with
  `ectt.ana` (host libclang) so that type spellings come from the real model:
  - *scalars*: integer, `_Bool`, `const`/`void` pointers, a typedef, globals.
  - *shapes*: struct, union, enum and anonymous types by value, arrays
    (`int g[2][3]`), function-pointer typedef and plain function pointer,
    pointer-to-const global, file statics, one static function.
- Artefacts generated: programmable, plain, "output" and user-region stubs;
  stub header; harness with and without cases; static-exposed harness;
  integration harness; Unity and cmocka files with and without cases;
  call-wrap seam.
- Every translation unit compiled on its own, then linked and run:

      docker run --rm --pull never --network none -v <temp dir>:/w gcc:14 \
          gcc -std=c99 -Wall -Wextra -Werror -I/w/standin -I/w/out/<unit> \
              -c /w/out/<unit>/<file>.c -o /tmp/o.o

  Link sets (same flags): harness-with-cases + UUT + programmable stubs +
  a `main` calling `ectt_run_generated_cases`; Unity or cmocka file + harness
  + UUT + programmable stubs; UUT + each other stub form; static-exposed
  harness + plain stubs.
- **`unity.h` and `cmocka.h` are minimal local stand-ins**, not the
  frameworks; no framework source was downloaded. GoogleTest is excluded.

## Result after the fixes

- 28 of 28 translation units compile with no diagnostic; every link set links
  and exits 0.
- Each unit has one case that passes and one with a call-count expectation
  that cannot be met. Harness runner, Unity and cmocka builds printed, for
  both units:

      RESULT scalars.pass pass
      FAILURE scalars.fail hal_tick_expect_calls 3 0 ectt-generated 1
      RESULT scalars.fail fail

  `ectt.exh.runner._parse_result_stream` read all six streams as one pass and
  one fail with one failure record.
- A variadic (not programmable) stub, alone and beside a programmable one,
  also compiles with the same flags.

## Fixed on the way

Each is pinned by golden text in `tests/gen/test_compile_fixes.py`.

| Compiler said | Cause | Fix |
|---|---|---|
| `expected '=' … before ':' token` | stub typedefs written as `typedef ref:type.x name;` | model references are spelled as C, dependencies first, function-pointer typedefs rendered |
| `unknown type name 'u16'`, incomplete type | types behind pointers not declared; by-value aggregates only forward-declared | pointee types declared; new `headers=` argument includes the user headers instead |
| conversion to incomplete / non-scalar type | `return (struct point)0;` | compound literal for aggregates and unresolved names |
| `unused parameter` | plain, output, user-region and fallback stubs; cmocka `setup`/`teardown` | `(void)name;` lines |
| `implicit declaration of ectt_stub_…`, `defined but not used` | harness with cases did not include `ectt_stubs.h`; its `static` cases had no caller | include added; `ectt_run_generated_cases` runs each case between setup and teardown |
| `conflicting types for 'g_grid'; have 'int[3][2]'` | nested array bounds joined in reverse | outer bound first |
| `conflicting types for 'g_label'; have 'char *'` | pointee `const` dropped | spelled from the model |

Two more fixes came from reading the code while making these; the compiler was
not run on the old text for either case:

- a non-void user-region stub with an empty body had no `return`; it now
  returns the default after the user region;
- with no programmable stub, the call-order helper would have been unused; it
  is now emitted only when a stub records calls.

Output bytes change for the forms above. A harness without cases, and
programmable stubs whose signatures need no new declaration, keep their
earlier text.

## Open findings (not fixed here)

1. **Top-level `const`/`volatile` is not in the analysis model.** For
   `const int g_limit;` or `volatile u16 g_status;` the harness declares
   `extern int g_limit;` and GCC refuses it
   (`conflicting type qualifiers for 'g_limit'`). Reproduced; the units above
   were then written without those qualifiers. The fix belongs in `ectt.ana`.
2. **Fixed later: the call-wrap seam did not intercept (TOOL-STB-090).**
   `#define clamp ectt_wrap_clamp` before the source include renamed the
   definition as well as the calls: `nm` showed `t ectt_wrap_clamp`, the
   original body. It compiled and linked, but a test could not substitute its
   own function. The seam now uses weak symbols; see
   `WP-GEN-11-analysis.md`.
3. **Without `headers=`, some types still cannot be generated:** by-value
   struct/union/enum and anonymous types (shapes does not compile that way;
   scalars does). Nothing in `src/` calls the stub generators yet, so no
   caller passes headers.

## Not checked

- `bool` from `<stdbool.h>`: the host libclang used for analysis has no
  builtin headers, so the units use `_Bool`.
- Raw array or function-pointer parameter spellings (`int (*)(int)`): the
  `type name` form of `FunctionSignature` cannot express them (read from the
  code, not compiled). Typedef'd function pointers were compiled.
- Cases do not call the UUT (that slot belongs to another component).
- The static-exposed harness has no result protocol; it was only built as a
  translation unit linked with plain stubs.
- Only `-std=c99`, `-O0`, hosted x86-64; no cross compiler, no target run.

## Addendum — 2026-11-29 overnight lane A run (open finding 1 fixed)

Finding 1 is fixed behind analysis-model **schema 1.7**:

- `GlobalVariableModel` and `ParameterModel` record the declaration's
  *top-level* `is_const` / `is_volatile` (serialized only when True, so
  pre-1.7 documents keep their exact shape; the reader refuses a non-boolean
  qualifier field fail-closed with `invalid_qualifier_field`). The type
  graph keeps shared, qualifier-free nodes: the builder now strips top-level
  const AND volatile from builtin spellings (it stripped only const before,
  which GCC caught as a duplicate `volatile` specifier once generation also
  spelled qualifiers — `extern const volatile volatile int`).
- A qualifier in an array declarator qualifies the elements and libclang
  reports it on the element type, so an array-typed declaration records the
  element's qualifiers (`const unsigned char g_buf[8]` → `is_const`).
- Generation applies the qualifiers at spelling time
  (`ectt.gen.globals.apply_top_level_qualifiers`): prefix for a base type,
  after the star for a pointer (`int * const`); extern declarations and the
  exposure records spell them; harness exposed signatures spell parameter
  qualifiers. Pointer-typed parameters still render the unresolved marker
  (pre-existing: pointer type-graph entries carry no spelling — recorded in
  the ledger, out of this item's scope).

Evidence: GCC 14.4.0 (`gcc:14` local image, `--pull never`, no network,
fresh temp directory as the only mount) compiled the UUT, the plain harness
and the static-exposure harness — the last holding both the qualified
definitions and the generated extern declarations in ONE translation unit,
the exact conflict site of the finding — with
`gcc -std=c99 -Wall -Wextra -Werror -I/w -c /w/<name> -o /tmp/o.o`:
all three translation units compile with no diagnostic. The units carry
`const int`, `volatile u16`, `const volatile int`, `const int *`,
`int * const`, `const unsigned char g_buf[8]` globals and a function with
`const int`/`volatile u16`/pointer parameters.

## Addendum — 2026-11-29 overnight lane A run (open finding 3 fixed)

Finding 3 is fixed: the stub generators (plain, programmable and reGEN) now
emit the **full definitions** a by-value signature needs, from the analysis
model, without `headers=`:

- a by-value use of a named struct/union emits the definition from the
  recorded members (pointer members keep the forward tag, by-value members
  have their own definitions emitted first, including through typedef
  chains); an enum emits its enumerators with their recorded values
  (libclang computes the implicit ones, so the spelling is semantically
  identical to the source); the tag typedef follows the definition;
- an anonymous aggregate behind a typedef is emitted as
  `typedef struct { … } name;` with its body spelled from the members;
- everything the model cannot define is **refused by name** before anything
  is emitted (`UnsupportedByValueTypeError`, reason
  `unsupported_by_value_type`): an incomplete record, a direct anonymous
  use (no typedef name — a C spelling cannot name it, so the realistic form
  is the model reference arriving as the signature's type string), or a
  member that cannot be spelled (which names the OUTER type). A type used
  only through a pointer or array parameter keeps the forward tag and is
  never refused.

Evidence: a shapes unit (nested struct by value, union with an array
member, enum with explicit values, two anonymous typedefs — one containing
a by-value enum and one a by-value struct) was analysed with the host
model; the signature was spelled from the real type graph; the
programmable stubs generated WITHOUT `headers=` compile, link against a
caller and a main, and the program runs — GCC 14.4.0 (`gcc:14`, `--pull
never`, no network, fresh temp directory as the only mount), all
translation units at `-std=c99 -Wall -Wextra -Werror`, link and run
`EXIT=0`.

## Addendum — 2026-12-04 overnight lane A run (cases call the UUT)

**What was already working before this change:** the generated case
functions opened a test (`ectt_begin_test`), programmed their stubs
(`render_stub_setup`), evaluated the stub call-count expectations
(`render_stub_expectations`, reported through `ectt_fail` with the expected
and the actual count) and closed the test (`ectt_end_test`). The case body
itself was empty — the "caller slot" was documented as belonging to
CMP-GEN — so a generated case never called the unit under test and never
compared a result. That is the gap this addendum closes.

**What changed:** a case may now declare a `UutCall`
(`ectt.gen.testbody.UutCall`): the UUT's name, the argument expressions and
the expected result. The harness resolves the call against the exposed
function's *spelled* signature (the same spelling the harness declares), so
the call and the declaration cannot drift apart. The rendered case calls the
UUT into `ectt_uut_result` and compares it; a mismatch is reported through
`ectt_fail("result", expected, actual, "ectt-generated", 1)`, so it reaches
the host runner as a FAILURE record. Scope is deliberately scalar: the
result rides the protocol's unsigned number token, so the return type must
be an integer scalar and the arguments integer expressions — anything else is
refused by name (`unsupported_uut_result_type`), never guessed. Other
refusals: `uut_argument_count` (arguments do not match the parameters),
`invalid_uut_argument` / `invalid_uut_expected` (empty text) and
`unknown_uut_function` (the unit does not expose that function). Cases
without a call render byte-identically to before.

**Evidence (GCC 14.4.0, `gcc:14`, `--pull never`, no network, a fresh temp
directory as the only mount):** a harness generated from the real analysis
model of `int hal_add(int a, int b) { return a + b; }` with two cases —
`uut.pass` calling `hal_add(2, 3)` expecting `5`, and `uut.fail` calling
the same with expecting `99` — compiles with the unit and a main at
`-std=c99 -Wall -Wextra -Werror`, links, and runs:

    RESULT uut.pass pass
    FAILURE uut.fail result 99 5 ectt-generated 1
    RESULT uut.fail fail

The captured stream is committed as a fixture
(`tests/gen/fixtures/gcc14/uut-cases-run.txt`, with the commands in that
directory's README); the test suite reads it with the real host reader
(`ectt.exh.runner._parse_result_stream`) and asserts the pass, the fail and
the failure record — the suite needs no Docker.

## Addendum — 2026-12-05 overnight lane A, item A2 (pointer and function-pointer parameters)

Before: a pointer-typed parameter (`int *v`, `char **argv`, `const char *s`) and
an array parameter (`int a[]`) rendered `ectt:unresolved-type(ref:type.…)`.
The harness's own spelling looked only at named entries, and a pointer or
array entry has no name. The parameter type was therefore not expressible.

After (`ectt.gen.harness`):

- `_resolve_type` spells pointer and array entries through the type graph
  (`spell_type`, the same function the global exposure uses). Pointer chains
  and const pointees are spelled, e.g. `char * *`, `const char *`.
- An array parameter decays to a pointer to its element (`int *a`), as C adjusts
  the parameter type.
- A raw function-pointer parameter (`int (*cb)(int)`, `int (**pp)(int)`, an array
  of them) and a raw function-pointer return type are **refused by name**:
  `GenError` with reason `unspellable_function_pointer`, naming the parameter
  and the function. The `type name` form cannot express them. A typedef of a
  function pointer is spelled by its name and is not refused.
- An unrecorded element type still renders the unresolved marker. It is not
  guessed.

No schema change was needed: the 1.7 model already records pointer targets,
array elements and function-pointer signatures.

Evidence, real extraction and real compile:

- A scratch unit with `int *`, `struct point *`, `const char *`, `char **`,
  `int a[]`, `int *const`, `struct point *` return, and a typedef'd function
  pointer was analysed by `ectt.ana` (host libclang). The generated harness
  declares `int * v`, `struct point * pt`, `const char * s`, `char * * argv`,
  `int * a`, `int * const q`, `cmp_fn f`, `struct point * r_ptr(void)`.
- The UUT and the generated harness compiled in `gcc:14` (GCC 14.4.0, `--pull
  never`, `--network none`, the scratch directory as the only mount) with
  `gcc -std=c99 -Wall -Wextra -Werror -c`. Both translation units: no diagnostic.
- The scratch unit with a raw function-pointer parameter is refused by name,
  not emitted.

Tests: `tests/gen/test_pointer_spelling.py` (10 tests: pointer to base and
struct, const forms, pointer to pointer, array parameter, typedef'd function
pointer, three refusal cases, unknown-element marker, and a real-extraction
test). The compile check above is a manual check, not part of the test
suite; the test suite needs no Docker.

Not checked: the static-exposed harness comment still spells parameters with
the old resolver (comment text only, never compiled); function-pointer
parameters are not supported by the harness, so a unit with one gets no
harness (the refusal names it).

## Addendum — 2026-12-05 overnight lane A, item A4 (bool, enum and floating UUT results)

Superseded in part by issue #436: integer, `_Bool` and enum results, typedef
names included, now compare as numbers and print through `ectt_value_token`;
the text below records the behaviour as of this addendum.

`UutCall` now compares three more result types. Integer results keep their
exact text (pinned by `tests/gen/test_uut_calls.py`).

- `_Bool`: compared as `long` (0/1); the actual value prints through
  `snprintf("%ld")`.
- `enum <tag>`: compared as `long`; printed signed, so a negative enumerator is
  faithful (the integer path's unsigned token would wrap it).
- `float` / `double`: compared within an **explicit** `tolerance` (a numeric C
  literal). `|result - expected| <= tolerance`; exact equality is never the
  default; a NaN result fails. The actual value prints with `%.17g`.
- A float result with no tolerance is refused (`float_tolerance_required`); a
  tolerance on an integer, bool or enum result is refused
  (`tolerance_not_applicable`); a tolerance without an expectation is refused.
- `long double`, pointers, aggregates and unresolved typedefs stay refused by
  name (`unsupported_uut_result_type`).
- The harness spells a named enum, struct or union with its keyword (`enum
  level`); before, the bare tag was emitted, which is not a C type.

Protocol check: `FAILURE` tokens travel through `ectt_write_token`, which
replaces whitespace with `_`, and the printed values contain no whitespace.
The protocol is unchanged.

Evidence (`gcc:14`, GCC 14.4.0, `--pull never`, `--network none`, a fresh
scratch directory as the only mount). The UUT `_Bool uut_is_even(int)`,
`enum level uut_level(int)` (`LEVEL_LOW = -1`), `double uut_half(double)`,
`float uut_scale(float)` and the harness with one pass and one fail case each
were compiled with `-std=c99 -Wall -Wextra -Werror -I/w`, linked with a `main`
that calls `ectt_run_generated_cases`, and run:

    RESULT bool.pass pass
    FAILURE bool.fail result 1 0 ectt-generated 1
    RESULT bool.fail fail
    RESULT enum.pass pass
    FAILURE enum.fail result -1 1 ectt-generated 1
    RESULT enum.fail fail
    RESULT double.pass pass
    FAILURE double.fail result 2.0 1.5 ectt-generated 1
    RESULT double.fail fail
    RESULT float.pass pass
    FAILURE float.fail result 9.0 1.5 ectt-generated 1
    RESULT float.fail fail

Tests: `tests/gen/test_uut_results.py` (17 tests: golden text per kind, tolerance
refusals, non-applicable tolerance, unsupported types by name, the quote guard,
the unchanged integer path, and the enum keyword in the harness).

Not checked: `snprintf` needs `<stdio.h>`; the result protocol includes it unless
the user defines `ECTT_STREAM_WRITE`, in which case the case section needs the
include from the user. `long double` results remain refused (see
`SECOND_PASS_A.md`).

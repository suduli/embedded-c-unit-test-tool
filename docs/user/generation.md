<!--
SPDX-License-Identifier: Apache-2.0
-->

# DRAFT: Generating tests: what exists today

> **Status: DRAFT** - written by the lane that checked it. This page describes
> only what the code does today and what the examples below print when run.
> Anything planned is marked **not yet available**. The final wording is the
> owner's decision.

## What can be generated today

From an analysis model (`ectt.ana`), the generator produces these pieces. Each
is a separate module; there is no single command that builds a runnable test
suite from a model (**not yet available** as one command; see
`docs/user/commands.md` for the commands that exist).

| piece | module | what it gives you |
|---|---|---|
| harness | `ectt.gen.harness` | one C translation unit with the unit's public functions exposed, the global variables the unit uses, the result stream, and marked user regions for your test cases |
| stubs | `ectt.gen.stubctl` | a stub for each external function you name: default, fixed, sequence or callback return modes, with recorded calls |
| call wrap seam | `ectt.gen.callwrap` | a seam that replaces intra-unit callees in a build, see below |
| test bodies | `ectt.gen.testbody` | per-case functions for calls that return an integer |

Generation does not compile anything. The harness and stub text is written
out and must be compiled by you (see "What needs a compiler").

## The harness

    from pathlib import Path
    from ectt.ana.persist import read_analysis_model
    from ectt.gen.harness import HarnessGenerator

    model = read_analysis_model(Path("analysis.json"))
    harness = HarnessGenerator(model, uut_path="unit.c").generate()

Run on the three-file sample in `tests/e2e/sample/` (its analysis model is
committed as `tests/e2e/expected/analysis.json`), this gives:

    header: unit.h functions: ['classify', 'scale'] globals: ['limit']

The harness includes `unit.h` when the compiler finds it (`__has_include`). The
sample has no such header, so the harness instead declares the unit's functions,
globals and the types they need from the analysis model. File-static functions
stay out of reach without `--expose-statics`. The Unity, CMocka and GoogleTest back-end files (`ectt.gen.backends`) do the same, with C linkage for the declarations. A header is still needed for a
compiler without `__has_include`, for macros and other names that are not in a
signature or a global's type, and for a type the model cannot spell. Stubs that
declare the same by-value `struct` or `enum` as the harness also need one.

A `typedef` of an anonymous `enum` is defined from the model, values included.
Test cases that program a stub using such an `enum` are refused, naming the type,
unless `--headers` names a header that defines it; the unit then needs its own
header too. A header for the unit is also needed when the `enum` is already
visible some other way, or it is defined twice: compile flags that force-include
(`-include`) the file defining it, or an integration harness where an earlier
unit's header includes it.

`__attribute__((packed))` after the closing brace of such an `enum` is kept.
Written between `enum` and `{`, the analysis records a named `enum` and the
attribute is lost, so give the unit a header for that form.

A `struct` or `union` packed with `#pragma pack` or `__attribute__((packed))`, or
over-aligned with `aligned` on the type itself, is written the same way, so it has
the same layout. The tool does not guess a layout it cannot write: a member packed
or aligned on its own or by its typedef, or `#pragma pack` and `aligned` acting on
one type. Then the harness does not compile (the compiler names the type), and
stubs that pass it by value are refused. Give such a unit a header, and name it
with `--headers` for the stubs. An `analysis.json` older than schema 1.10 records
no layout, so run `analyze` again.

## Pointer parameters in a test case

In a `.tests` case the value `[n]` gives a pointer parameter an array of `n`
elements (1 to 1024). `buf[0]` or `cfg[0].gain` sets one of them; the rest are
zero. What the function must have written goes under `expected.out_parameters`:

    inputs:
      parameters:
        cfg: "[1]"
        cfg[0].gain: "5"
        buf: "[8]"
        buf[0]: "1"
        len: "8"
        out: "[1]"
    expected:
      out_parameters:
        buf[1]: "5"
        out[0]: "8"

- A failed output is reported as `param.<path>`, for example `param.out[0]`.
- `out` alone means `out[0]` when it points to a scalar.
- A float output needs `comparison.<path>.absolute`.
- Any other value, such as `NULL`, stays a C expression. Such a parameter has no
  elements and no expected outputs.
- A sized array parameter (`int a[4]`) is given by its elements, without a count.

Refused by name: elements without a count, a count or an index out of range, and
an output the function cannot write because the parameter points to `const`. The
analysis does not record the `const` of an array parameter (`const int a[]`) or
of a `typedef const`, so an output of those is compared instead. A tolerance whose
name fits both an expected global and an expected output is refused.

The elements live on the stack: 1024 elements of a large struct can overflow it,
and the case then ends as an error. Without a header, a struct with a member of an
unnamed enum or union type does not compile; give the unit a header.

For a unit without a header, the harness defines a `struct` or `union` that such a
parameter points to. With programmed stubs and `--headers`, those headers must
define it instead. Hand-written test code must not define it a second time.

## Stubs

An external function you want to replace is described by its signature:

    from ectt.gen.stubs import FunctionSignature
    from ectt.gen.stubctl import generate_programmable_stubs

    unit = generate_programmable_stubs(
        [FunctionSignature(name="clamp_step", return_type="int", parameters=(("int", "value"),))]
    )

Running this gives `stub_names: ('clamp_step',)` with nothing unsupported.

A `typedef` of an anonymous `struct` or `union` is defined from the model, even
when it is only used through a pointer. Packing and alignment are written back as
described above.

Test cases that program a stub using such a type are refused, naming it, when the
harness already defines it (the unit's own signatures or globals use it, or
`--expose-statics` is set), unless `--headers` names a header that defines it; the
unit then needs its own header too, and that header needs an include guard.

A header for the unit is also needed when the type is already visible some other
way, or it is defined twice: compile flags that force-include (`-include`) the
file defining it, or an integration harness where an earlier unit's header
includes it.

Stubs whose signature the control block cannot express are still emitted, as
plain default stubs marked as unsupported, and configuring them raises an
error. Running this:

    FunctionSignature(name="log_it", return_type="int", parameters=(("const char *", "fmt"), ("...", "")))

gives `unsupported: (('log_it', 'variadic parameter list'),)`. Parameters that
are function pointers or arrays are refused in the same way.

## Call wrapping and the modified-copy rule

A call wrap lets a test replace a function that the unit defines and calls
itself. For a function with external linkage this needs nothing from you: a
strong definition in another translation unit replaces it. A `static` function
has no symbol to replace, so the generator makes a copy of the source file in
which the `static` keyword is removed from that function, and the build tests
the copy.

Example, run as written:

    from ectt.gen.callwrap import plan_call_wraps, render_call_wrap_seam

    src = "static int scale_raw(int x) { return x * 2; }\nint scale(int x) { return scale_raw(x); }\n"
    plan = plan_call_wraps(("scale_raw",), ("scale_raw",), static_functions=("scale_raw",))
    seam = render_call_wrap_seam(plan, "src/adc.c", source_text=src)

`seam.copy_name` is `adc_ectt_wrap.c`, and the copy begins with the marker
`ectt:call-wrap-copy: scale_raw is tested from adc_ectt_wrap.c, a modified copy
of src/adc.c (removed: static)`.

So a result from a wrapped static function describes the **modified copy**,
not the file you ship. The report model can record this (see `ectt.rep.model`,
`ModifiedCopy`), and the HTML report then has a section "Modified copy tested"
that says so. **Not yet available:** the generator does not yet pass that
record into the reports it writes; it must be wired by the caller.

Refused, with the reason the code gives:

- a function that is not defined in the unit (`not_internal_callee`);
- an `inline` function with external linkage: its calls would still reach the
  original body (`external_inline`);
- a `static` definition that is not spelled out in the file, for example a
  storage class hidden in a macro or a definition in a header
  (`static_not_located`);
- a `static` function that shares a declaration with other declarators
  (`shared_declaration`).

## Types that are refused

- A call in a test case whose return type is not an integer scalar (`int`,
  `long`, `long int`, `unsigned`, `unsigned int`, `unsigned long`) cannot have
  its result compared: the generator refuses with `unsupported_uut_result_type`.
- Stub parameters that are variadic, function pointers or arrays (see Stubs).
- Stub names and parameter names that are not C identifiers, and values that
  would put statements into generated C, are refused (`invalid_signature`,
  `unsafe_value`).

## What needs a compiler

- Generation (`HarnessGenerator`, the stub and wrap modules) does not invoke a
  compiler. It is deterministic text output.
- Building and running the harness needs a C compiler and your own build step.
  The coverage path (`ectt.cov`) reads gcov output that a compiler produces.
- For coverage with MC/DC the captured compiler must be GCC 14 or later; the
  end-to-end sample was captured with GCC 14.4.0 in Docker (see
  `tests/e2e/fixtures/README.md`).
- Running a compiled harness through the host runner is covered by
  `ectt.exh`; the CLI form of that is `host-run` in `ectt --list-commands`.

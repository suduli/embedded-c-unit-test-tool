# WP-REP-04 / WP-COV-10 — MC/DC report detail and the documented gap

TOOL-REP-050, TOOL-COV-060, TOOL-COV-090, TOOL-REP-140 (MC/DC parts); written 2026-11-28. Modules `ectt.rep.html`, `ectt.rep.certification`, page `docs/user/mcdc.md`.

## What is delivered

- `render_html(..., mcdc=McdcResult)`: a per-decision MC/DC section — one
  table per recorded decision (function:line, expression as written, each
  condition with its two directions), the result's totals and completeness,
  and every unmeasured decision named with its reason. The form (`masking`)
  and the mechanism (`gcc -fcondition-coverage`) with the compiler version
  are stated on the section, and on an unmeasured result too.
- Direction wording is a fixed vocabulary: `shown` / `not shown` / `unknown`.
  `False` is never worded as "was never true" — the records show what a
  condition decided, not everything it ever was; a test pins `"never"` out
  of the page. `None` renders `unknown`.
- The certification report carries an `mcdc` block (status, reason, form,
  mechanism, compiler, covered/total, complete, unique-cause wording) and
  the `mcdc_measured` claim is supported only by a supplied, *measured*
  result; an unmeasured result is refused as a claim and named under
  `not_claimed` with its reason. Unique-cause MC/DC is a fixed
  "not claimed" line: nothing this tool measures establishes it.
- `docs/user/mcdc.md` (DRAFT): masking vs unique-cause stated precisely,
  with the corpus case (`divergent.c`) and the real-fixture evidence; no
  claim about any certification authority's acceptance of masking MC/DC.

## Evidence

`tests/rep/test_html_mcdc.py` (detail, wording pins, byte stability, NUL and
surrogate refusals) and the MC/DC block of `tests/rep/test_certification.py`
(claim rules, not-claimed reasons, the never-unique-cause pin). The corpus
case the user page cites is `tests/cov/corpus/` from the same run; the real
GCC 14.4.0 record it cites is `tests/cov/fixtures/gcc14/mcdc.gcov.json`.

## Fixed on the way

- The certification report's not-claimed reason for MC/DC said "TOOL-COV-050
  is not implemented" — stale since `ectt.cov.mcdc.measure_mcdc` landed; it
  now states the actual situation (no data supplied / unmeasured with the
  result's reason).
- `UNMEASURED_METRICS`' docstring said no data class produces MC/DC — also
  stale; MC/DC travels as its own input, not as a totals metric.

## Observed

- A measured result with unrecorded decisions (incomplete) still counts as
  measured data for the claim: the fraction is over what GCC recorded, the
  unrecorded decisions are named with reasons, and `complete` states the gap.
  Excluding such a result from the claim is a stricter call the owner can
  make later; today the claim matches the data's own status word.
- The scope statement's `coverage_metrics_not_measured` lists `mcdc` unless
  a measured result is supplied — an unmeasured result still shows there,
  where its reason is carried by the `not_claimed` entry.

## Not done (WP-REP-04 is not complete without these)

- The PDF and plain-text formats have no MC/DC section; TOOL-REP-050 landed
  on the HTML report only. The text report's control-character refusal (this
  run's B6) is what a text MC/DC section would build on.
- No caller passes an `mcdc` result into `render_html` yet (CLI/archive
  wiring is outside this item's packages).
- `docs/user/mcdc.md` is a DRAFT; the certification-authority question it
  explicitly refuses to answer is the owner's.

## Update 2026-12-11

`coverage-run` now passes the MC/DC result into `render_html` (`ectt.cli.coverage_run`,
`tests/cli/test_coverage_run.py`), closing the second point above. The text and PDF reports still
have no MC/DC section.

## Update 2026-12-11 (incomplete results)

A certification report no longer makes the `mcdc_measured` claim from an incomplete MC/DC result: one
with a non-constant decision that has no record, or with no known decision list. The report says why.
Constant decisions do not count. I have not measured how often `-O2` builds lose records on real code.

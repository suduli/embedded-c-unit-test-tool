# Qualification scope

The block below is the output of `ectt.qua.qualification_scope`. Edit that module,
not this page; `tests/qua/test_no_overclaim.py` compares the two.

```text
Qualification scope statement
=============================

This tool does not claim certification or qualification it does not hold; no certificate is issued with it.

Tool classification: OPEN — tool classification decision pending (WP-QUA-01)

What the tool provides (evidence in this repository):
- Determinism, source immutability and output confinement are implemented and verified against the PLAN-001 §5.4 exit criterion for WP-CORE-01. [evidence: docs/verification/WP-CORE-01-analysis.md]
- The structured error model, fail-safe transaction and cooperative cancellation (WP-CORE-02 mechanisms) are implemented and tested. [evidence: docs/verification/WP-CORE-02-analysis.md]
- A provenance/version-identification facility exists and is tested; embedding into every generated artifact is still open. [evidence: docs/verification/WP-CORE-04-analysis.md]
- Plain-text schema-versioned project store, compilation-database ingestion, C front-end and interface/type extraction are implemented with test evidence. [evidence: docs/verification/WP-PRJ-01-analysis.md, docs/verification/WP-ING-01-analysis.md, docs/verification/WP-ANA-01-analysis.md, docs/verification/WP-ANA-02-analysis.md]
- The engine API protocol (versioned hello negotiation, operation catalogue with CLI equivalents, local-only stdio transport with SDD-002 §9.2 framing) is implemented and tested. [evidence: docs/verification/WP-API-01-analysis.md, docs/verification/WP-API-02-analysis.md]
- The catalogue-generated non-interactive CLI with documented exit codes and a pinned container-execution contract is implemented. [evidence: docs/verification/WP-CLI-01-analysis.md, docs/verification/WP-CLI-02-analysis.md, docs/verification/WP-CLI-03-analysis.md]
- The three validation spikes (CFG sufficiency, nested type-aware editor, packaging) carry verified recorded evidence; the clean-machine endpoint-security check of the packaging spike is still open. [evidence: docs/verification/WP-SPIKE-01-analysis.md, docs/verification/WP-SPIKE-02-analysis.md, docs/verification/WP-SPIKE-03-analysis.md]

What remains the user's responsibility:
- The tool is not certified: all certification activity, safety-case argumentation and assessor interaction remain the user's responsibility.
- The user must qualify the tool in their own process context; the provided evidence is a starting point, not a substitute for their qualification plan.
- Generated harnesses are outputs to be reviewed, not trusted evidence: the user remains responsible for their correctness in the target context.
- Coverage interpretation (including unmeasured constructs) remains the user's responsibility; the tool reports what it measured and nothing more.

Statement revision: 2026-11-18 (single source: ectt.qua)
```

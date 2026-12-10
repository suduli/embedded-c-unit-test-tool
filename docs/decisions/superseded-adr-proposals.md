# Superseded ADR proposals

These branches were not merged into `main`. Each one conflicts with a decision
that `main` already records. Keep them as history; do not merge them.

| Branch | Commit | Proposal | Superseded by |
|---|---|---|---|
| `docs/adr-002-data-format` | `fc71c0e` | ADR-002 proposal: TOML under a strings-only profile (*Proposed, 2026-09-25*) | ADR-002 *Accepted, 2026-09-26*: restricted YAML, single adapter (`ADR-002-project-data-format.md`). The proposal's file name also collides with that ADR. |
| `fix/aif-provider-traceability` | `5aabbf5` | Allocate the ADR-008 AI-provider requirements and restore the trace gate | The 2026-10-17 correction in `ADR-008-ai-structured-decision-provider.md` (`3e60d10`): AI-provider extensibility is `TOOL-PLG-100`, and `TOOL-PLG-080` keeps load-failure handling. The trace and plan gates pass on `main`. |

The TOML probe in `spikes/adr-002-format-probe/` exists only on
`docs/adr-002-data-format`. It is kept there for reference, not merged.

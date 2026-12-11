# Branch and pull-request audit (TASK-021), 2026-12-11

Read-only: no branch, pull request or issue was changed. Compared with `origin/main`.
"Ahead" counts commits not reachable from main; "unmatched" those with no equal patch in main
(a squash merge leaves commits unmatched even though their content landed).

## Summary

| Recommendation | Branches |
|---|---:|
| keep: open pull request | 6 |
| likely safe: its pull request was merged; check for later commits | 6 |
| review before deleting: holds commits not in main | 3 |
| safe to delete: contained in main | 548 |
| safe to delete: every commit has an equal patch in main | 49 |

## Pull requests 4 and 6

| PR | State | Branch | Title | Recommendation |
|---|---|---|---|---|
| #4 | open | `fix/aif-provider-traceability` | Allocate the ADR-008 AI-provider requirements and restore the trace gate | owner: merge or close |
| #6 | merged | `codex/github-projects-workflow` | Add GitHub Projects workflow for the ECTT — Delivery board | nothing to do |

## Branches

| Where | Branch | Last commit | Ahead | Unmatched | Pull request | Recommendation |
|---|---|---|---:|---:|---|---|
| local | `board/e09-task-019-readme` | 2026-12-11 | 1 | 1 | #424 open | keep: open pull request |
| local | `board/e09-task-020-idcheck` | 2026-12-11 | 2 | 2 | #425 open | keep: open pull request |
| local | `fix/aif-provider-traceability` | 2026-09-25 | 1 | 1 | #4 open | keep: open pull request |
| remote | `board/e09-task-019-readme` | 2026-12-11 | 1 | 1 | #424 open | keep: open pull request |
| remote | `board/e09-task-020-idcheck` | 2026-12-11 | 2 | 2 | #425 open | keep: open pull request |
| remote | `fix/aif-provider-traceability` | 2026-09-25 | 1 | 1 | #4 open | keep: open pull request |
| local | `board/e01-core-08` | 2026-12-11 | 2 | 2 | #403 merged | likely safe: its pull request was merged; check for later commits |
| local | `board/e03-atg-adr` | 2026-12-11 | 2 | 2 | #412 merged | likely safe: its pull request was merged; check for later commits |
| local | `board/e04-exh-04-run` | 2026-12-11 | 3 | 3 | #415 merged | likely safe: its pull request was merged; check for later commits |
| remote | `board/e01-core-08` | 2026-12-11 | 2 | 2 | #403 merged | likely safe: its pull request was merged; check for later commits |
| remote | `board/e03-atg-adr` | 2026-12-11 | 2 | 2 | #412 merged | likely safe: its pull request was merged; check for later commits |
| remote | `board/e04-exh-04-run` | 2026-12-11 | 3 | 3 | #415 merged | likely safe: its pull request was merged; check for later commits |
| local | `claude/festive-perlman-9571c2` | 2026-11-29 | 2 | 2 | #204 closed | review before deleting: holds commits not in main |
| local | `docs/adr-002-data-format` | 2026-09-25 | 2 | 2 | none | review before deleting: holds commits not in main |
| remote | `claude/festive-perlman-9571c2` | 2026-11-29 | 2 | 2 | #204 closed | review before deleting: holds commits not in main |
| local | `claude/compassionate-pike-67d5c0` | 2026-11-29 | 0 | 0 | #203 merged | safe to delete: contained in main |
| local | `claude/mcdc-core` | 2026-11-28 | 0 | 0 | none | safe to delete: contained in main |
| local | `claude/sad-kowalevski-3b1b3b` | 2026-09-27 | 0 | 0 | none | safe to delete: contained in main |
| local | `docs/pending-decisions` | 2026-11-28 | 0 | 0 | none | safe to delete: contained in main |
| local | `docs/record-superseded-adr-proposals` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `docs/tracker-sync-20261128` | 2026-11-28 | 0 | 0 | none | safe to delete: contained in main |
| local | `docs/tracker-sync-mcdc` | 2026-11-28 | 0 | 0 | #200 merged | safe to delete: contained in main |
| local | `docs/tracker-sync-night27` | 2026-11-29 | 0 | 0 | none | safe to delete: contained in main |
| local | `epic/e01-platform-and-persistence` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `epic/e02-comprehension` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `epic/e03-synthesis` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `epic/e04-realization` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `epic/e05-evidence` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `epic/e06-interfaces` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `epic/e07-assurance-and-ecosystem` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `epic/e08-validation-spikes` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `epic/rust-e1-rust-migration` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `fix/ci-ubuntu-hang` | 2026-11-28 | 0 | 0 | #199 merged | safe to delete: contained in main |
| local | `fix/e2e-sample-eol` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `glm-night/20261119-a` | 2026-11-19 | 0 | 0 | none | safe to delete: contained in main |
| local | `glm-night/20261119-b` | 2026-11-19 | 0 | 0 | none | safe to delete: contained in main |
| local | `glm-night/20261120-a` | 2026-11-21 | 0 | 0 | none | safe to delete: contained in main |
| local | `glm-night/20261120-b` | 2026-11-21 | 0 | 0 | none | safe to delete: contained in main |
| local | `glm-night/20261120-merge-check` | 2026-11-21 | 0 | 0 | none | safe to delete: contained in main |
| local | `glm-night/20261120-rv1-atg-cbt` | 2026-11-21 | 0 | 0 | none | safe to delete: contained in main |
| local | `glm-night/20261120-rv2-gen-tcm-ext` | 2026-11-21 | 0 | 0 | none | safe to delete: contained in main |
| local | `glm-night/20261120-rv3-mig` | 2026-11-21 | 0 | 0 | none | safe to delete: contained in main |
| local | `glm-night/20261120-rv4-trc-rep-core` | 2026-11-21 | 0 | 0 | none | safe to delete: contained in main |
| local | `glm-night/20261120-tracker` | 2026-11-21 | 0 | 0 | none | safe to delete: contained in main |
| local | `glm-night/20261121-a` | 2026-11-21 | 0 | 0 | none | safe to delete: contained in main |
| local | `glm-night/20261121-b` | 2026-11-21 | 0 | 0 | none | safe to delete: contained in main |
| local | `glm-night/20261122-a` | 2026-11-22 | 0 | 0 | none | safe to delete: contained in main |
| local | `glm-night/20261122-b` | 2026-11-22 | 0 | 0 | none | safe to delete: contained in main |
| local | `glm-night/20261123-a` | 2026-11-23 | 0 | 0 | none | safe to delete: contained in main |
| local | `glm-night/20261123-b` | 2026-11-27 | 0 | 0 | none | safe to delete: contained in main |
| local | `glm-night/20261127-a` | 2026-11-28 | 0 | 0 | none | safe to delete: contained in main |
| local | `glm-night/20261127-b` | 2026-11-29 | 0 | 0 | none | safe to delete: contained in main |
| local | `glm-night/20261129-a` | 2026-12-04 | 0 | 0 | none | safe to delete: contained in main |
| local | `glm-night/20261129-b` | 2026-11-29 | 0 | 0 | none | safe to delete: contained in main |
| local | `glm-night/20261204-a` | 2026-12-05 | 0 | 0 | #206 merged | safe to delete: contained in main |
| local | `glm-night/20261204-b` | 2026-12-05 | 0 | 0 | #207 merged | safe to delete: contained in main |
| local | `integrate/night-20261127` | 2026-11-29 | 0 | 0 | #201 merged | safe to delete: contained in main |
| local | `integrate/night-20261204` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `night27/gcc14-verification` | 2026-11-29 | 0 | 0 | #202 merged | safe to delete: contained in main |
| local | `task/rust-t1-1-write-the-rust-architecture-adr-that-supersed` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/rust-t1-2-correct-stale-documentation` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/rust-t1-3-resolve-the-licence-inconsistency-needs-maint` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/rust-t1-4-write-the-gui-spike-brief-egui-vs-tauri-slint` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/rust-t1-5-define-the-product-readiness-gate-that-unbloc` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/rust-t10-1-run-the-same-scenario-in-egui-and-tauri` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/rust-t10-2-record-the-gui-framework-decision-needs-main` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/rust-t10-3-build-the-virtualized-hierarchical-tree` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/rust-t10-4-build-the-typed-nested-data-editor` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/rust-t10-5-build-the-code-view-with-coverage-overlay` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/rust-t10-6-check-accessibility-of-the-chosen-gui` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/rust-t11-1-benchmark-release-profiles` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/rust-t11-2-build-the-windows-portable-zip-and-per-user` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/rust-t11-3-build-the-ubuntu-archive-and-optional-deb` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/rust-t11-4-set-up-the-supply-chain` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/rust-t11-5-assess-qualification-impact-and-create-evide` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/rust-t11-6-retire-python-from-the-shipped-core-runtime` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/rust-t2-1-build-the-benchmark-corpus` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/rust-t2-2-measure-cpu-peak-rss-startup-and-wall-time` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/rust-t2-3-attribute-time-to-libclang-python-and-externa` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/rust-t2-4-turn-measured-numbers-into-srs-targets` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/rust-t3-1-create-golden-fixtures-from-the-python-engine` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/rust-t3-2-build-the-differential-runner` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/rust-t3-3-test-cancellation-and-orphan-processes` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/rust-t3-4-make-tests-cli-runnable-against-either-binary` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/rust-t4-1-port-the-canonical-json-writer` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/rust-t4-2-port-sha-256-provenance-and-staleness-digests` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/rust-t4-3-port-the-seeded-shuffle-exactly` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/rust-t4-4-port-exact-fraction-arithmetic` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/rust-t4-5-audit-determinism-on-every-serialized-path` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/rust-t5-1-choose-the-yaml-parser-after-verifying-mainte` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/rust-t5-2-implement-the-restricted-yaml-adapter` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/rust-t5-3-fuzz-and-property-test-the-yaml-and-json-pars` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/rust-t5-4-port-the-project-store-and-schema-migration` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/rust-t6-1-build-the-clang-sys-adapter` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/rust-t6-2-create-one-libclang-index-per-worker` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/rust-t6-3-port-function-type-global-and-call-graph-extr` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/rust-t6-4-run-the-differential-test-on-the-corpus` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/rust-t6-5-decide-the-cfg-approach-for-par-070-and-uix-2` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/rust-t7-1-port-harness-and-stub-generation-fff` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/rust-t7-2-compile-generated-c-with-gcc-14-and-clang` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/rust-t7-3-build-the-process-supervisor` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/rust-t7-4-preserve-every-result-class` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/rust-t7-5-add-the-resource-governor` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/rust-t8-1-port-gcov-and-llvm-cov-normalization-aggregat` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/rust-t8-2-port-mc-dc-independence-and-masking-logic` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/rust-t8-3-port-the-report-renderers` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/rust-t9-1-build-the-clap-cli-with-identical-commands-an` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/rust-t9-2-implement-framed-json-ipc-over-stdio` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/rust-t9-3-preserve-error-codes-and-diagnostic-fields` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/rust-t9-4-replace-python-plugins-with-versioned-json-su` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-aif-01-provider-abstraction-and-local-model-runtime` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-aif-02-optionality-separability-and-default-off` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-aif-03-data-egress-control-and-pre-use-disclosure` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-aif-04-generated-artifact-validation-and-rejection-r` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-aif-05-append-only-ai-provenance-replay-constraints` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-aif-06-time-and-token-bounds-on-ai-operations` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-aif-07-local-model-integrity-and-hardware-requiremen` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-aif-08-ai-assisted-test-case-generation` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-aif-09-ai-assisted-stub-body-generation` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-aif-10-ai-assisted-test-failure-explanation` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-aif-11-ai-assisted-naming-and-documentation` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-aif-12-certification-evidence-review-and-exclusion-m` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-aif-13-ai-proposed-requirement-to-test-links` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-aif-14-typed-decision-evaluation-validation-and-prov` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-aif-15-local-enterprise-substitution-and-all-role-ex` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-aif-16-configurable-remote-structured-decision-defau` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-ana-01-c-front-end-binding-and-dialect-support` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-ana-02-interface-and-type-extraction` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-ana-03-call-graph-and-scope-classification` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-ana-04-analysis-model-persistence-and-schema-version` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-ana-05-control-flow-graph-capability` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-ana-06-static-function-testability-and-macro-resolut` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-ana-07-partial-failure-resilience` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-ana-08-analysis-model-decision-inventory` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-ana-09-value-ranges-and-dimension-metadata-in-the-an` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-api-01-engine-api-protocol-operation-catalogue-and-v` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-api-02-local-only-transport-with-no-network-listener` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-api-03-cli-and-gui-round-trip-equivalence` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-atg-01-validation-port-and-generated-case-lifecycle` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-atg-02-symbolic-execution-engine-adapter` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-atg-03-bounded-model-checking-engine` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-atg-04-targeted-generation-against-uncovered-constru` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-atg-05-generation-reporting-bounds-and-capability-li` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-bld-01-host-build-orchestration-and-incremental-rebu` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-bld-02-sanitizer-integration` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-bld-03-cross-compiled-target-build` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-cbt-01-suite-re-execution-without-regeneration` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-cbt-02-change-impact-analysis-and-subset-execution` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-cbt-03-run-comparison-and-coverage-delta` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-cbt-04-test-suite-minimization` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-cli-01-non-interactive-cli-generated-from-the-operat` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-cli-02-stable-documented-exit-codes` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-cli-03-container-execution` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-cli-04-reference-ci-pipelines-and-artifact-caching` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-cli-05-ci-sharding-and-report-merge` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-core-01-determinism-source-immutability-and-output-c` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-core-02-structured-error-model-fail-safe-termination` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-core-03-platform-baseline-and-offline-guarantee` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-core-04-provenance-record-and-version-identification` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-core-05-performance-scale-and-memory-envelope` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-core-06-logging-and-diagnostic-bundle` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-core-07-user-documentation-and-text-externalisation` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-core-08-self-verification-of-the-tool-s-own-source` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-cov-01-statement-and-branch-coverage-from-compiler-b` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-cov-02-coverage-merge-and-per-test-attribution` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-cov-03-coverage-threshold-enforcement` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-cov-04-function-and-function-call-coverage` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-cov-05-mc-dc-measurement-and-form-declaration` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-cov-06-uninstrumentable-expression-detection` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-cov-07-bare-metal-coverage-retrieval` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-cov-08-unit-under-test-versus-harness-coverage-separ` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-cov-09-coverage-by-analysis-justification-with-diges` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-cov-10-unique-cause-mc-dc-support-or-documented-gap` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-cov-11-control-coupling-and-data-coupling-analysis` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-exh-01-host-execution-and-per-test-result-reporting` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-exh-02-crash-isolation-timeout-and-process-exit-stat` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-exh-03-parallel-test-execution` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-exh-04-debugger-launch-with-entry-breakpoint` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-ext-01-simulator-execution-qemu-and-renode` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-ext-02-hardware-execution-and-flashing-via-debug-pro` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-ext-03-target-result-retrieval-channels-and-protocol` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-ext-04-host-and-target-test-parity` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-ext-05-hardware-inventory-and-target-failure-classif` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-ext-06-suite-splitting-and-on-target-footprint-docum` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-ext-07-user-supplied-target-execution-methods` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-gen-01-harness-generation-core` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-gen-02-framework-back-ends-unity-and-cmocka` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-gen-03-static-exposure-and-integration-scope-harness` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-gen-04-regeneration-contract-and-conflict-reporting` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-gen-05-link-closure-and-unresolved-reference-reporti` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-gen-06-stub-generation-core` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-gen-07-stub-behaviour-programming` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-gen-08-stub-scope-control-and-indirect-call-stubbing` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-gen-09-stub-regeneration-and-unsupported-construct-f` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-gen-10-googletest-back-end-host-only` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-gen-11-call-wrapping-of-intra-unit-calls` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-gui-01-application-shell-installability-and-platform` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-gui-02-project-and-environment-management-workflow` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-gui-03-integration-scope-creation-and-dependency-pre` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-gui-04-build-progress-and-navigable-compiler-diagnos` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-gui-05-navigation-tree-status-aggregation-filter-and` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-gui-06-execution-control-and-per-test-result-present` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-gui-07-console-pane-reproducing-engine-commands` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-gui-08-coverage-summary-annotation-and-basic-html-re` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-gui-09-actionable-error-messaging` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-gui-10-tabular-data-driven-test-case-editor` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-gui-11-nested-type-aware-value-editor` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-gui-12-stub-configuration-view` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-gui-13-ranged-and-boundary-input-authoring` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-gui-14-c-source-test-editor-with-syntax-highlighting` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-gui-15-debugger-launch-from-the-application` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-gui-16-mc-dc-per-condition-detail-view` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-gui-17-graphical-control-flow-view-with-coverage-ove` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-gui-18-non-blocking-interface-during-long-operations` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-gui-19-coverage-by-analysis-justification-capture` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-gui-20-in-application-report-generation-and-viewing` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-gui-21-traceability-matrix-view-with-navigation` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-gui-22-keyboard-driven-workflow` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-ing-01-compilation-database-ingestion` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-ing-02-alternative-ingestion-paths` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-ing-03-ingestion-diagnostics-persistence-and-stalene` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-ing-04-test-scope-model-and-resolution` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-ing-05-scope-conflict-detection-and-external-depende` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-ing-06-multi-toolchain-ingestion` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-ing-07-authored-link-plan-ingestion-and-validation` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-mig-01-execution-of-existing-unity-and-cmocka-suites` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-mig-02-ceedling-project-import` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-mig-03-interchange-format-documentation` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-mig-04-commercial-tool-and-csv-test-data-import` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-mig-05-import-fidelity-reporting` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-mig-06-coexistence-with-another-tool-on-one-project` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-mig-07-migration-assessment-mode` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-pkg-01-offline-non-admin-runtime-free-installation` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-pkg-02-self-contained-archivable-release-identity` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-pkg-03-side-by-side-versions-and-confirmed-upgrade` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-pkg-04-documented-uninstallation` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-pkg-05-versioned-ci-container-image` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-pkg-06-shared-read-only-multi-user-installation` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-pkg-07-license-policy-process-isolation-and-automate` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-pkg-08-separable-restrictively-licensed-optional-com` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-pkg-09-installation-without-administrative-privilege` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-plg-01-extension-point-definition-and-versioning` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-plg-02-extension-discovery-and-load-failure-isolatio` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-plg-03-built-ins-implemented-through-public-extensio` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-plg-04-ai-provider-extension-protocol-registration-a` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-prj-01-plain-text-schema-versioned-project-store` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-prj-02-diff-stable-sharded-storage-for-concurrent-ed` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-prj-03-schema-migration-with-explicit-confirmation` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-prj-04-dangling-reference-detection` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-prj-05-archival-export-and-reproduction-verification` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-qua-01-tool-classification-analysis-and-confidence-l` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-qua-02-tool-operational-requirements-specification` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-qua-03-user-executable-validation-suite` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-qua-04-known-error-list-maintained-per-release` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-qua-05-development-process-and-change-control-docume` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-qua-06-standards-objective-mapping` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-qua-07-explicit-statement-of-what-is-and-is-not-qual` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-qua-08-templates-for-user-tool-qualification-artifac` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-rep-01-single-intermediate-report-model` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-rep-02-machine-readable-outputs-junit-and-cobertura` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-rep-03-html-report-with-annotated-source` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-rep-04-mc-dc-condition-detail-rendering` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-rep-05-certification-verification-report-and-scope-s` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-rep-06-report-provenance-and-format-version-stabilit` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-rep-07-paginated-pdf-archival-rendering` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-rep-08-cross-unit-summary-and-coverage-trend` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-rep-09-report-generation-from-archived-result-data` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-rep-10-coverage-interchange-import-and-export` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-rep-11-report-format-extension-point` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-rep-12-reconstructable-open-result-export-with-test` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-sec-01-release-signing-and-software-bill-of-material` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-sec-02-reproducible-build-and-pinned-dependency-inte` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-sec-03-untrusted-project-warning-and-configuration-i` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-sec-04-log-and-diagnostic-content-control` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-sec-05-security-disclosure-process-and-supported-ver` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-sec-06-restricted-execution-context-for-harnesses` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-sec-07-target-supplied-data-treated-as-untrusted` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-sec-08-credential-storage-via-platform-secure-storag` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-sec-09-dependency-vulnerability-scanning-in-ci` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-spike-01-cfg-sufficiency-spike-python-clang-against` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-spike-02-nested-type-aware-test-data-editor-spike-in` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-spike-03-pyinstaller-distribution-spike-onto-clean-w` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-tch-01-declarative-compiler-configuration-format` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-tch-02-host-compiler-support-gcc-and-clang` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-tch-03-cross-toolchain-support-and-shipped-configura` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-tch-04-capability-declaration-and-compiler-version-g` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-tch-05-multi-toolchain-builds-and-reproducible-conta` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-tch-06-proprietary-compiler-support` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-tch-07-first-run-environment-verification` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-tcm-01-test-cases-authored-in-c` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-tcm-02-data-driven-test-case-model-and-on-disk-forma` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-tcm-03-expected-value-comparison-engine` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-tcm-04-suites-selective-execution-and-test-independe` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-tcm-05-ranged-and-robustness-input-generation` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-tcm-06-test-case-interchange-import-and-export` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-tcm-07-boundary-equivalence-and-classification-tree` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-trc-01-requirement-association-and-bidirectional-mat` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-trc-02-unlinked-requirement-and-unlinked-test-report` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-trc-03-requirement-import-from-reqif-csv-and-plain-t` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-trc-04-reqif-export-and-external-traceability-tool-i` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `task/wp-trc-05-source-element-linking-and-requirement-change` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `claude/compassionate-pike-67d5c0` | 2026-11-29 | 0 | 0 | #203 merged | safe to delete: contained in main |
| remote | `docs/record-superseded-adr-proposals` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `docs/tracker-sync-mcdc` | 2026-11-28 | 0 | 0 | #200 merged | safe to delete: contained in main |
| remote | `docs/tracker-sync-night27` | 2026-11-29 | 0 | 0 | none | safe to delete: contained in main |
| remote | `epic/e01-platform-and-persistence` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `epic/e02-comprehension` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `epic/e03-synthesis` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `epic/e04-realization` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `epic/e05-evidence` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `epic/e06-interfaces` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `epic/e07-assurance-and-ecosystem` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `epic/e08-validation-spikes` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `epic/rust-e1-rust-migration` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `fix/ci-ubuntu-hang` | 2026-11-28 | 0 | 0 | #199 merged | safe to delete: contained in main |
| remote | `fix/e2e-sample-eol` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `glm-night/20261204-a` | 2026-12-05 | 0 | 0 | #206 merged | safe to delete: contained in main |
| remote | `glm-night/20261204-b` | 2026-12-05 | 0 | 0 | #207 merged | safe to delete: contained in main |
| remote | `integrate/night-20261127` | 2026-11-29 | 0 | 0 | #201 merged | safe to delete: contained in main |
| remote | `integrate/night-20261129` | 2026-12-04 | 0 | 0 | #205 merged | safe to delete: contained in main |
| remote | `night27/gcc14-verification` | 2026-11-29 | 0 | 0 | #202 merged | safe to delete: contained in main |
| remote | `task/rust-t1-1-write-the-rust-architecture-adr-that-supersed` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/rust-t1-2-correct-stale-documentation` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/rust-t1-3-resolve-the-licence-inconsistency-needs-maint` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/rust-t1-4-write-the-gui-spike-brief-egui-vs-tauri-slint` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/rust-t1-5-define-the-product-readiness-gate-that-unbloc` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/rust-t10-1-run-the-same-scenario-in-egui-and-tauri` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/rust-t10-2-record-the-gui-framework-decision-needs-main` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/rust-t10-3-build-the-virtualized-hierarchical-tree` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/rust-t10-4-build-the-typed-nested-data-editor` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/rust-t10-5-build-the-code-view-with-coverage-overlay` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/rust-t10-6-check-accessibility-of-the-chosen-gui` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/rust-t11-1-benchmark-release-profiles` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/rust-t11-2-build-the-windows-portable-zip-and-per-user` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/rust-t11-3-build-the-ubuntu-archive-and-optional-deb` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/rust-t11-4-set-up-the-supply-chain` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/rust-t11-5-assess-qualification-impact-and-create-evide` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/rust-t11-6-retire-python-from-the-shipped-core-runtime` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/rust-t2-1-build-the-benchmark-corpus` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/rust-t2-2-measure-cpu-peak-rss-startup-and-wall-time` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/rust-t2-3-attribute-time-to-libclang-python-and-externa` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/rust-t2-4-turn-measured-numbers-into-srs-targets` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/rust-t3-1-create-golden-fixtures-from-the-python-engine` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/rust-t3-2-build-the-differential-runner` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/rust-t3-3-test-cancellation-and-orphan-processes` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/rust-t3-4-make-tests-cli-runnable-against-either-binary` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/rust-t4-1-port-the-canonical-json-writer` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/rust-t4-2-port-sha-256-provenance-and-staleness-digests` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/rust-t4-3-port-the-seeded-shuffle-exactly` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/rust-t4-4-port-exact-fraction-arithmetic` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/rust-t4-5-audit-determinism-on-every-serialized-path` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/rust-t5-1-choose-the-yaml-parser-after-verifying-mainte` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/rust-t5-2-implement-the-restricted-yaml-adapter` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/rust-t5-3-fuzz-and-property-test-the-yaml-and-json-pars` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/rust-t5-4-port-the-project-store-and-schema-migration` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/rust-t6-1-build-the-clang-sys-adapter` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/rust-t6-2-create-one-libclang-index-per-worker` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/rust-t6-3-port-function-type-global-and-call-graph-extr` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/rust-t6-4-run-the-differential-test-on-the-corpus` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/rust-t6-5-decide-the-cfg-approach-for-par-070-and-uix-2` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/rust-t7-1-port-harness-and-stub-generation-fff` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/rust-t7-2-compile-generated-c-with-gcc-14-and-clang` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/rust-t7-3-build-the-process-supervisor` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/rust-t7-4-preserve-every-result-class` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/rust-t7-5-add-the-resource-governor` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/rust-t8-1-port-gcov-and-llvm-cov-normalization-aggregat` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/rust-t8-2-port-mc-dc-independence-and-masking-logic` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/rust-t8-3-port-the-report-renderers` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/rust-t9-1-build-the-clap-cli-with-identical-commands-an` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/rust-t9-2-implement-framed-json-ipc-over-stdio` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/rust-t9-3-preserve-error-codes-and-diagnostic-fields` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/rust-t9-4-replace-python-plugins-with-versioned-json-su` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-aif-01-provider-abstraction-and-local-model-runtime` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-aif-02-optionality-separability-and-default-off` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-aif-03-data-egress-control-and-pre-use-disclosure` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-aif-04-generated-artifact-validation-and-rejection-r` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-aif-05-append-only-ai-provenance-replay-constraints` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-aif-06-time-and-token-bounds-on-ai-operations` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-aif-07-local-model-integrity-and-hardware-requiremen` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-aif-08-ai-assisted-test-case-generation` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-aif-09-ai-assisted-stub-body-generation` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-aif-10-ai-assisted-test-failure-explanation` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-aif-11-ai-assisted-naming-and-documentation` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-aif-12-certification-evidence-review-and-exclusion-m` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-aif-13-ai-proposed-requirement-to-test-links` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-aif-14-typed-decision-evaluation-validation-and-prov` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-aif-15-local-enterprise-substitution-and-all-role-ex` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-aif-16-configurable-remote-structured-decision-defau` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-ana-01-c-front-end-binding-and-dialect-support` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-ana-02-interface-and-type-extraction` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-ana-03-call-graph-and-scope-classification` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-ana-04-analysis-model-persistence-and-schema-version` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-ana-05-control-flow-graph-capability` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-ana-06-static-function-testability-and-macro-resolut` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-ana-07-partial-failure-resilience` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-ana-08-analysis-model-decision-inventory` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-ana-09-value-ranges-and-dimension-metadata-in-the-an` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-api-01-engine-api-protocol-operation-catalogue-and-v` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-api-02-local-only-transport-with-no-network-listener` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-api-03-cli-and-gui-round-trip-equivalence` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-atg-01-validation-port-and-generated-case-lifecycle` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-atg-02-symbolic-execution-engine-adapter` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-atg-03-bounded-model-checking-engine` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-atg-04-targeted-generation-against-uncovered-constru` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-atg-05-generation-reporting-bounds-and-capability-li` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-bld-01-host-build-orchestration-and-incremental-rebu` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-bld-02-sanitizer-integration` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-bld-03-cross-compiled-target-build` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-cbt-01-suite-re-execution-without-regeneration` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-cbt-02-change-impact-analysis-and-subset-execution` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-cbt-03-run-comparison-and-coverage-delta` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-cbt-04-test-suite-minimization` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-cli-01-non-interactive-cli-generated-from-the-operat` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-cli-02-stable-documented-exit-codes` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-cli-03-container-execution` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-cli-04-reference-ci-pipelines-and-artifact-caching` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-cli-05-ci-sharding-and-report-merge` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-core-01-determinism-source-immutability-and-output-c` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-core-02-structured-error-model-fail-safe-termination` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-core-03-platform-baseline-and-offline-guarantee` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-core-04-provenance-record-and-version-identification` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-core-05-performance-scale-and-memory-envelope` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-core-06-logging-and-diagnostic-bundle` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-core-07-user-documentation-and-text-externalisation` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-core-08-self-verification-of-the-tool-s-own-source` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-cov-01-statement-and-branch-coverage-from-compiler-b` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-cov-02-coverage-merge-and-per-test-attribution` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-cov-03-coverage-threshold-enforcement` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-cov-04-function-and-function-call-coverage` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-cov-05-mc-dc-measurement-and-form-declaration` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-cov-06-uninstrumentable-expression-detection` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-cov-07-bare-metal-coverage-retrieval` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-cov-08-unit-under-test-versus-harness-coverage-separ` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-cov-09-coverage-by-analysis-justification-with-diges` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-cov-10-unique-cause-mc-dc-support-or-documented-gap` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-cov-11-control-coupling-and-data-coupling-analysis` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-exh-01-host-execution-and-per-test-result-reporting` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-exh-02-crash-isolation-timeout-and-process-exit-stat` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-exh-03-parallel-test-execution` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-exh-04-debugger-launch-with-entry-breakpoint` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-ext-01-simulator-execution-qemu-and-renode` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-ext-02-hardware-execution-and-flashing-via-debug-pro` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-ext-03-target-result-retrieval-channels-and-protocol` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-ext-04-host-and-target-test-parity` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-ext-05-hardware-inventory-and-target-failure-classif` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-ext-06-suite-splitting-and-on-target-footprint-docum` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-ext-07-user-supplied-target-execution-methods` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-gen-01-harness-generation-core` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-gen-02-framework-back-ends-unity-and-cmocka` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-gen-03-static-exposure-and-integration-scope-harness` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-gen-04-regeneration-contract-and-conflict-reporting` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-gen-05-link-closure-and-unresolved-reference-reporti` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-gen-06-stub-generation-core` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-gen-07-stub-behaviour-programming` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-gen-08-stub-scope-control-and-indirect-call-stubbing` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-gen-09-stub-regeneration-and-unsupported-construct-f` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-gen-10-googletest-back-end-host-only` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-gen-11-call-wrapping-of-intra-unit-calls` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-gui-01-application-shell-installability-and-platform` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-gui-02-project-and-environment-management-workflow` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-gui-03-integration-scope-creation-and-dependency-pre` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-gui-04-build-progress-and-navigable-compiler-diagnos` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-gui-05-navigation-tree-status-aggregation-filter-and` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-gui-06-execution-control-and-per-test-result-present` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-gui-07-console-pane-reproducing-engine-commands` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-gui-08-coverage-summary-annotation-and-basic-html-re` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-gui-09-actionable-error-messaging` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-gui-10-tabular-data-driven-test-case-editor` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-gui-11-nested-type-aware-value-editor` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-gui-12-stub-configuration-view` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-gui-13-ranged-and-boundary-input-authoring` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-gui-14-c-source-test-editor-with-syntax-highlighting` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-gui-15-debugger-launch-from-the-application` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-gui-16-mc-dc-per-condition-detail-view` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-gui-17-graphical-control-flow-view-with-coverage-ove` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-gui-18-non-blocking-interface-during-long-operations` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-gui-19-coverage-by-analysis-justification-capture` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-gui-20-in-application-report-generation-and-viewing` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-gui-21-traceability-matrix-view-with-navigation` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-gui-22-keyboard-driven-workflow` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-ing-01-compilation-database-ingestion` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-ing-02-alternative-ingestion-paths` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-ing-03-ingestion-diagnostics-persistence-and-stalene` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-ing-04-test-scope-model-and-resolution` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-ing-05-scope-conflict-detection-and-external-depende` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-ing-06-multi-toolchain-ingestion` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-ing-07-authored-link-plan-ingestion-and-validation` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-mig-01-execution-of-existing-unity-and-cmocka-suites` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-mig-02-ceedling-project-import` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-mig-03-interchange-format-documentation` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-mig-04-commercial-tool-and-csv-test-data-import` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-mig-05-import-fidelity-reporting` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-mig-06-coexistence-with-another-tool-on-one-project` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-mig-07-migration-assessment-mode` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-pkg-01-offline-non-admin-runtime-free-installation` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-pkg-02-self-contained-archivable-release-identity` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-pkg-03-side-by-side-versions-and-confirmed-upgrade` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-pkg-04-documented-uninstallation` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-pkg-05-versioned-ci-container-image` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-pkg-06-shared-read-only-multi-user-installation` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-pkg-07-license-policy-process-isolation-and-automate` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-pkg-08-separable-restrictively-licensed-optional-com` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-pkg-09-installation-without-administrative-privilege` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-plg-01-extension-point-definition-and-versioning` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-plg-02-extension-discovery-and-load-failure-isolatio` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-plg-03-built-ins-implemented-through-public-extensio` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-plg-04-ai-provider-extension-protocol-registration-a` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-prj-01-plain-text-schema-versioned-project-store` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-prj-02-diff-stable-sharded-storage-for-concurrent-ed` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-prj-03-schema-migration-with-explicit-confirmation` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-prj-04-dangling-reference-detection` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-prj-05-archival-export-and-reproduction-verification` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-qua-01-tool-classification-analysis-and-confidence-l` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-qua-02-tool-operational-requirements-specification` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-qua-03-user-executable-validation-suite` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-qua-04-known-error-list-maintained-per-release` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-qua-05-development-process-and-change-control-docume` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-qua-06-standards-objective-mapping` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-qua-07-explicit-statement-of-what-is-and-is-not-qual` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-qua-08-templates-for-user-tool-qualification-artifac` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-rep-01-single-intermediate-report-model` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-rep-02-machine-readable-outputs-junit-and-cobertura` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-rep-03-html-report-with-annotated-source` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-rep-04-mc-dc-condition-detail-rendering` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-rep-05-certification-verification-report-and-scope-s` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-rep-06-report-provenance-and-format-version-stabilit` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-rep-07-paginated-pdf-archival-rendering` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-rep-08-cross-unit-summary-and-coverage-trend` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-rep-09-report-generation-from-archived-result-data` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-rep-10-coverage-interchange-import-and-export` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-rep-11-report-format-extension-point` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-rep-12-reconstructable-open-result-export-with-test` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-sec-01-release-signing-and-software-bill-of-material` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-sec-02-reproducible-build-and-pinned-dependency-inte` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-sec-03-untrusted-project-warning-and-configuration-i` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-sec-04-log-and-diagnostic-content-control` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-sec-05-security-disclosure-process-and-supported-ver` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-sec-06-restricted-execution-context-for-harnesses` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-sec-07-target-supplied-data-treated-as-untrusted` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-sec-08-credential-storage-via-platform-secure-storag` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-sec-09-dependency-vulnerability-scanning-in-ci` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-spike-01-cfg-sufficiency-spike-python-clang-against` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-spike-02-nested-type-aware-test-data-editor-spike-in` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-spike-03-pyinstaller-distribution-spike-onto-clean-w` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-tch-01-declarative-compiler-configuration-format` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-tch-02-host-compiler-support-gcc-and-clang` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-tch-03-cross-toolchain-support-and-shipped-configura` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-tch-04-capability-declaration-and-compiler-version-g` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-tch-05-multi-toolchain-builds-and-reproducible-conta` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-tch-06-proprietary-compiler-support` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-tch-07-first-run-environment-verification` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-tcm-01-test-cases-authored-in-c` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-tcm-02-data-driven-test-case-model-and-on-disk-forma` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-tcm-03-expected-value-comparison-engine` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-tcm-04-suites-selective-execution-and-test-independe` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-tcm-05-ranged-and-robustness-input-generation` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-tcm-06-test-case-interchange-import-and-export` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-tcm-07-boundary-equivalence-and-classification-tree` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-trc-01-requirement-association-and-bidirectional-mat` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-trc-02-unlinked-requirement-and-unlinked-test-report` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-trc-03-requirement-import-from-reqif-csv-and-plain-t` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-trc-04-reqif-export-and-external-traceability-tool-i` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| remote | `task/wp-trc-05-source-element-linking-and-requirement-change` | 2026-12-10 | 0 | 0 | none | safe to delete: contained in main |
| local | `board/cli-01-wire-commands` | 2026-12-11 | 1 | 0 | #398 merged | safe to delete: every commit has an equal patch in main |
| local | `board/e01-core-04` | 2026-12-11 | 1 | 0 | #404 merged | safe to delete: every commit has an equal patch in main |
| local | `board/e01-core-05` | 2026-12-11 | 1 | 0 | #400 merged | safe to delete: every commit has an equal patch in main |
| local | `board/e01-core-07` | 2026-12-11 | 1 | 0 | #399 merged | safe to delete: every commit has an equal patch in main |
| local | `board/e01-core-07b` | 2026-12-11 | 1 | 0 | none | safe to delete: every commit has an equal patch in main |
| local | `board/e01-prj-02` | 2026-12-11 | 1 | 0 | #397 merged | safe to delete: every commit has an equal patch in main |
| local | `board/e01-prj-04` | 2026-12-11 | 1 | 0 | #401 merged | safe to delete: every commit has an equal patch in main |
| local | `board/e01-prj-05` | 2026-12-11 | 1 | 0 | #402 merged | safe to delete: every commit has an equal patch in main |
| local | `board/e01-prj-05-note` | 2026-12-11 | 1 | 0 | #405 merged | safe to delete: every commit has an equal patch in main |
| local | `board/e02-ana-05` | 2026-12-11 | 1 | 0 | #406 merged | safe to delete: every commit has an equal patch in main |
| local | `board/e02-ana-07-analyze` | 2026-12-11 | 1 | 0 | #411 merged | safe to delete: every commit has an equal patch in main |
| local | `board/e02-ing-02` | 2026-12-11 | 1 | 0 | #407 merged | safe to delete: every commit has an equal patch in main |
| local | `board/e02-ing-07` | 2026-12-11 | 1 | 0 | #408 merged | safe to delete: every commit has an equal patch in main |
| local | `board/e02-task-106` | 2026-12-11 | 1 | 0 | #410 merged | safe to delete: every commit has an equal patch in main |
| local | `board/e02-tch-02-flaky` | 2026-12-11 | 1 | 0 | #420 merged | safe to delete: every commit has an equal patch in main |
| local | `board/e02-tch-03` | 2026-12-11 | 1 | 0 | #409 merged | safe to delete: every commit has an equal patch in main |
| local | `board/e03-atg-02-adapter` | 2026-12-11 | 1 | 0 | #413 merged | safe to delete: every commit has an equal patch in main |
| local | `board/e03-gen-01-note` | 2026-12-11 | 1 | 0 | #414 merged | safe to delete: every commit has an equal patch in main |
| local | `board/e04-bld-03-evidence` | 2026-12-11 | 1 | 0 | #416 merged | safe to delete: every commit has an equal patch in main |
| local | `board/e04-exh-01-digits` | 2026-12-11 | 1 | 0 | #417 merged | safe to delete: every commit has an equal patch in main |
| local | `board/e04-t14-exit-criteria` | 2026-12-11 | 1 | 0 | #419 merged | safe to delete: every commit has an equal patch in main |
| local | `board/e05-cov-05-note` | 2026-12-11 | 1 | 0 | #418 merged | safe to delete: every commit has an equal patch in main |
| local | `board/e07-sec-09-audit` | 2026-12-11 | 1 | 0 | #421 merged | safe to delete: every commit has an equal patch in main |
| local | `board/e09-task-017-tracker` | 2026-12-11 | 1 | 0 | #422 merged | safe to delete: every commit has an equal patch in main |
| local | `board/e09-task-018-html` | 2026-12-11 | 1 | 0 | #423 merged | safe to delete: every commit has an equal patch in main |
| remote | `board/cli-01-wire-commands` | 2026-12-11 | 1 | 0 | #398 merged | safe to delete: every commit has an equal patch in main |
| remote | `board/e01-core-04` | 2026-12-11 | 1 | 0 | #404 merged | safe to delete: every commit has an equal patch in main |
| remote | `board/e01-core-05` | 2026-12-11 | 1 | 0 | #400 merged | safe to delete: every commit has an equal patch in main |
| remote | `board/e01-core-07` | 2026-12-11 | 1 | 0 | #399 merged | safe to delete: every commit has an equal patch in main |
| remote | `board/e01-prj-02` | 2026-12-11 | 1 | 0 | #397 merged | safe to delete: every commit has an equal patch in main |
| remote | `board/e01-prj-04` | 2026-12-11 | 1 | 0 | #401 merged | safe to delete: every commit has an equal patch in main |
| remote | `board/e01-prj-05` | 2026-12-11 | 1 | 0 | #402 merged | safe to delete: every commit has an equal patch in main |
| remote | `board/e01-prj-05-note` | 2026-12-11 | 1 | 0 | #405 merged | safe to delete: every commit has an equal patch in main |
| remote | `board/e02-ana-05` | 2026-12-11 | 1 | 0 | #406 merged | safe to delete: every commit has an equal patch in main |
| remote | `board/e02-ana-07-analyze` | 2026-12-11 | 1 | 0 | #411 merged | safe to delete: every commit has an equal patch in main |
| remote | `board/e02-ing-02` | 2026-12-11 | 1 | 0 | #407 merged | safe to delete: every commit has an equal patch in main |
| remote | `board/e02-ing-07` | 2026-12-11 | 1 | 0 | #408 merged | safe to delete: every commit has an equal patch in main |
| remote | `board/e02-task-106` | 2026-12-11 | 1 | 0 | #410 merged | safe to delete: every commit has an equal patch in main |
| remote | `board/e02-tch-02-flaky` | 2026-12-11 | 1 | 0 | #420 merged | safe to delete: every commit has an equal patch in main |
| remote | `board/e02-tch-03` | 2026-12-11 | 1 | 0 | #409 merged | safe to delete: every commit has an equal patch in main |
| remote | `board/e03-atg-02-adapter` | 2026-12-11 | 1 | 0 | #413 merged | safe to delete: every commit has an equal patch in main |
| remote | `board/e03-gen-01-note` | 2026-12-11 | 1 | 0 | #414 merged | safe to delete: every commit has an equal patch in main |
| remote | `board/e04-bld-03-evidence` | 2026-12-11 | 1 | 0 | #416 merged | safe to delete: every commit has an equal patch in main |
| remote | `board/e04-exh-01-digits` | 2026-12-11 | 1 | 0 | #417 merged | safe to delete: every commit has an equal patch in main |
| remote | `board/e04-t14-exit-criteria` | 2026-12-11 | 1 | 0 | #419 merged | safe to delete: every commit has an equal patch in main |
| remote | `board/e05-cov-05-note` | 2026-12-11 | 2 | 0 | #418 merged | safe to delete: every commit has an equal patch in main |
| remote | `board/e07-sec-09-audit` | 2026-12-11 | 1 | 0 | #421 merged | safe to delete: every commit has an equal patch in main |
| remote | `board/e09-task-017-tracker` | 2026-12-11 | 1 | 0 | #422 merged | safe to delete: every commit has an equal patch in main |
| remote | `board/e09-task-018-html` | 2026-12-11 | 1 | 0 | #423 merged | safe to delete: every commit has an equal patch in main |

## Other hygiene

- `git worktree list` shows 22 worktrees. A branch checked out in a worktree cannot be deleted until the worktree is removed; removing worktrees needs the owner's approval.
- This audit ran from a working session, so a few branches belong to work still open that day.

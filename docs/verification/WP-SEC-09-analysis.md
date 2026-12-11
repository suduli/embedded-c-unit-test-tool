# Verification Analysis Note — WP-SEC-09 (dependency vulnerability scanning)

TOOL-SEC-100 (priority S, method I). Written 2026-12-11.

`.github/workflows/dependency-audit.yml` scans the exact versions installed for the tool and its
tests with `pip-audit` 2.9.0, on every pull request, on pushes to `main` and weekly. The report
and the scanned versions go to the job summary and to a downloadable artifact; a matching
advisory fails the job.

## Limits

- Python packages only. The `libclang` wheel's bundled native library, and the separately
  installed compilers and CBMC, are not scanned.
- "Publish" means the workflow run's summary and artifact (GitHub keeps artifacts for a limited
  time), not a page for users.
- Actions are pinned to release tags, not commit hashes, as in the other workflows.

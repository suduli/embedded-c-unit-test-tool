# Second pass (lane A) — items needing a human

| item | what is needed | why it needs a human | where |
|---|---|---|---|
| A3 | A machine with Docker Desktop running (the sanctioned `gcc:14` image is local; never pulled) so the generated harnesses and stubs can be compiled, linked and run with `-Wall -Wextra -Werror` and the exposed generator bugs fixed. | The whole item is a real-compiler compile check: no GCC exists on this host, installing one is forbidden by the queue, and Docker Desktop was not running at execution time (ledger, Environment notes). The run command is `MSYS_NO_PATHCONV=1 docker run --rm --network none -v <absolute temp dir>:/w gcc:14 sh -c '...'`; re-run the item unchanged once Docker is up. | src/ectt/gen/, tests/gen/, docs/verification/WP-GEN-compile-check-analysis.md |

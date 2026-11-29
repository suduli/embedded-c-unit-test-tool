# Plan to run now (2026-11-29 queues)

Starting point: local `main` 2e079ad, the same as GitHub. 4212 tests pass, 6 skipped, 2 known disagreements (xfail).

## What to do
1. Keep Docker Desktop running (the `gcc:14` image must stay installed).
2. Open two GLM (ZAI) chats, Chat A and Chat B.
3. Paste into Chat A the whole file `docs/glm-night/overnight-20261129/LANE_A_queue.md`.
4. Paste into Chat B the whole file `docs/glm-night/overnight-20261129/LANE_B_queue.md`.
5. Both stop by themselves at 05:30, or earlier when their list is done.

## What each chat does
- Chat A (5 tasks): fix what the real compiler found in generated test code (const/volatile, struct types, calling the code under test), MC/DC detail in command-line reports, one command list.
- Chat B (5 tasks): settle the two MC/DC example disagreements, check condition direction on more C shapes, study MC/DC with optimization on, update the draft user pages, extra tests.

## Waiting on your decisions (not in the queues)
- How to count incomplete MC/DC results with optimization on.
- What replaces the call-wrap mechanism, which compiles but does not intercept.
- Whether PDF and text reports get an MC/DC section.
- Whether JUnit output keeps the digest in the `hostname` field.

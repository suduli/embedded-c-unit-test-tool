# Plan to run now (2026-12-04 queues)

Starting point: `main` cc38378, the same as GitHub.

## What to do
1. Start Docker Desktop and leave it running (the `gcc:14` image must stay installed).
2. Open two GLM (ZAI) chats, Chat A and Chat B.
3. Paste into Chat A the whole file `docs/glm-night/overnight-20261204/LANE_A_queue.md`.
4. Paste into Chat B the whole file `docs/glm-night/overnight-20261204/LANE_B_queue.md`.
5. Both stop by themselves at 05:30, or earlier when their list is done.

## What each chat does
- Chat A (5 tasks): read real code that uses standard headers, handle pointer parameters, add a command that generates the tests, more result types, extra tests.
- Chat B (5 tasks): one full run on a small sample project and a list of what breaks, fix muddled worked examples, say in reports when a modified copy was tested, harder tests of the result reader, a DRAFT user page.

## Waiting on your decisions (not in the queues)
- How to count incomplete MC/DC results with compiler optimization on.
- Whether PDF and text reports get an MC/DC section.
- Whether JUnit output keeps the digest in the `hostname` field.
- ADR-007 (installer) and which debugger front-end to use (SRS question 9).

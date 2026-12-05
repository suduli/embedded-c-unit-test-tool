"""Generate the 2026-12-04 queues (make the tool work end to end on real code). Regenerate, do not edit outputs."""
from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("prev", HERE.parent / "overnight-20261119" / "build_overnight_plan.py")
prev = importlib.util.module_from_spec(spec)  # type: ignore[arg-type]
sys.modules["prev"] = prev
spec.loader.exec_module(prev)  # type: ignore[union-attr]

DAY = "20261204"
BASE = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, cwd=HERE).stdout.strip()
PASSED = "4304 passed, 6 skipped"

OWNER = ("Owner answers, quoted: MC/DC is 'Masking + document gap'; a GCC older than 14 is 'Say not available'; "
         "'GCC only'; compiler 'Docker gcc:14'.")
DOCKER = ("A real GCC 14.4.0 is available ONLY as the local Docker image `gcc:14`: "
          "`MSYS_NO_PATHCONV=1 docker run --rm --network none -v <absolute temp dir>:/w gcc:14 sh -c '...'`. Never pull "
          "images, never install a compiler, never mount anything but a new temp directory holding copies, never put a "
          "delete command inside the container script (use a fresh directory instead). The test suite must not need "
          "Docker: commit captured output as fixtures with the commands used. If Docker is not running, record "
          "`SKIPPED (docker)` for items that need it.")
OPEN = ("Open owner decisions, never decide them: how incomplete -O2 MC/DC counts are treated; MC/DC sections in "
        "PDF and text reports; the JUnit hostname digest; ADR-007; SRS-Q9. Call wrapping uses weak symbols (merged).")
DOC = " Record what was done in docs/verification/{wp}.md in the style of the existing notes."

# key -> (title, goal, allowed paths, est k)
ITEMS = {
    "A1": ("Analyse code that includes standard headers",
        "Real embedded C includes <stdint.h>, <stdbool.h> and <stddef.h>, and the libclang used for analysis has no "
        "builtin headers, so such units fail to parse. Let the analyzer take the configured compiler's system include "
        "directories (probe them through an injected runner, e.g. the output of `-E -v`; capture the real gcc:14 "
        "output with Docker as a fixture) and pass them as system includes. Never ship or copy compiler headers into "
        "the repository. A failed probe is a named result, never a silent guess. Tests need no Docker." +
        DOC.format(wp="WP-ANA-system-headers-analysis"),
        ["src/ectt/ana/", "src/ectt/tch/", "src/ectt/ing/", "tests/ana/", "tests/tch/", "tests/ing/",
         "docs/verification/WP-ANA-system-headers-analysis.md"], 220),
    "A2": ("Spell pointer and function-pointer parameters in generated code",
        "Pointer-typed parameters render the 'unresolved' marker and raw function-pointer spellings cannot be "
        "expressed (see 'Not checked' in the GEN compile note). Record what is needed in the analysis model (new schema "
        "version only if required; update every consumer that pins the version) and spell them correctly, or refuse by "
        "name. Compile the results with -Wall -Wextra -Werror. Tests: pointer to base, to struct, const forms, pointer "
        "to pointer, array parameter, function pointer, refusal case." + DOC.format(wp="WP-GEN-compile-check-analysis"),
        ["src/ectt/ana/", "src/ectt/gen/", "src/ectt/mig/", "tests/ana/", "tests/gen/", "tests/mig/",
         "docs/reference/", "docs/verification/WP-GEN-compile-check-analysis.md"], 220),
    "A3": ("A command that generates the harness and stubs",
        "Nothing in src/ calls the stub generators and there is no command to generate a harness. Add one operation to "
        "the default catalogue and the CLI that takes an analysis model and a unit and writes harness and stubs into an "
        "output root (confined, deterministic, no overwrite of user edits: reuse the regeneration contract), passing "
        "headers= where the model needs it. Stable exit codes. Compile the written output with Docker once and record "
        "it. Tests: happy path, unknown unit, existing edited file, byte-stable output.",
        ["src/ectt/cli/", "src/ectt/api/", "src/ectt/gen/", "tests/cli/", "tests/api/", "tests/gen/", "docs/reference/"], 220),
    "A4": ("Unit-under-test calls with bool, enum and floating results",
        "UutCall supports integer scalar results only. Add _Bool, enum and floating results (floating with an explicit "
        "tolerance, never exact equality by default); anything else stays refused by name. Read the host result "
        "protocol first: if a value cannot be carried faithfully, refuse it and record a second-pass row rather than "
        "change the protocol. Compile and run one pass and one fail case of each with Docker.",
        ["src/ectt/gen/", "tests/gen/", "docs/verification/WP-GEN-compile-check-analysis.md"], 170),
    "A5": ("Mutation-style tests for the new analyzer and generator code",
        "Tests only. Hand-written mutants in a temp copy of the code added by A1 to A4; add tests for survivors. Run a "
        "canary mutant first to prove the shadow copy is really what is tested. Report to "
        "docs/glm-night/overnight-20261204/mutation-ana-gen.md. No src/ edits.",
        ["tests/ana/", "tests/gen/", "tests/cli/", "docs/glm-night/overnight-20261204/"], 130),
    "B1": ("End-to-end run on a small sample project",
        "Write a small multi-file C sample under tests/e2e/sample/ (a few functions with branches, a global, a "
        "dependency to stub; no standard headers). Drive the real code: analyse, generate harness and stubs, compile "
        "and run with Docker gcc:14 with coverage and MC/DC, read the results, merge two runs, write the HTML report. "
        "Commit the captured outputs so the test suite checks the chain without Docker. Do not fix product code: every "
        "step that does not work or needs a workaround is a finding, listed in "
        "docs/glm-night/overnight-20261204/e2e-findings.md with the exact command and error.",
        ["tests/e2e/", "docs/glm-night/overnight-20261204/"], 240),
    "B2": ("Say in reports when a wrapped build tested a modified copy",
        "Call wrapping of a static function compiles a modified copy of the source and marks it in the generated C, "
        "but no report reads that. Add an optional input to the report model and HTML report listing the copied file, "
        "the functions and the removed keywords, with a plain statement that a copy was tested. Existing reports "
        "without it stay byte-identical. Import only narrow data from other packages. Wiring a caller is out of scope: "
        "record it as a second-pass row.",
        ["src/ectt/rep/", "tests/rep/"], 150),
    "B3": ("Correct the MC/DC corpus explanations",
        "In tests/cov/corpus/expected/divergent.json the reason given for index 1 says the decision outcome stays 1 "
        "while also calling the condition shown to decide. Check every 'why' text in the corpus against the masking "
        "rule it claims and rewrite any that is wrong or self-contradictory. Expected values change only with a written "
        "derivation and never merely to match GCC.",
        ["tests/cov/"], 80),
    "B4": ("DRAFT user page for generating tests",
        "Write docs/user/generation.md (DRAFT): what can be generated today, call wrapping and its modified-copy rule, "
        "the types that are refused, what needs a compiler. Describe only what exists; run each example. Keep the page "
        "tests green.",
        ["docs/user/", "tests/core/"], 110),
    "B5": ("Tests for the host result reader against hostile output",
        "Tests only. Seeded random and hand-written hostile result streams (truncated, interleaved, huge numbers, "
        "control characters, duplicate test ids) fed to the host result reader: it must never report a pass that the "
        "stream does not support. A real defect is pinned with a strict xfail and a second-pass row.",
        ["tests/exh/"], 120),
}
LANE_A = ["A1", "A2", "A3", "A4", "A5"]
LANE_B = ["B1", "B3", "B2", "B5", "B4"]


def block(n, lane, key):
    title, goal, allowed, est = ITEMS[key]
    ledger = f"docs/glm-night/overnight-{DAY}/LANE_{lane}_LEDGER.md"
    sp = f"docs/glm-night/overnight-{DAY}/SECOND_PASS_{lane}.md"
    paths = ", ".join(f"`{p}`" for p in allowed + [ledger, sp])
    return "\n".join([
        f"### {n}. {key}: {title}", "",
        f"- Estimate {est}k tokens, hard cap {int(est * 1.3)}k, or 3 failed gate attempts, then PARTIAL and move on.",
        f"- Goal: {goal}",
        f"- Allowed paths: {paths}. Anything else: do not edit; write the needed change in the second-pass file.",
        "- Done when: tests pass (happy path plus at least two error cases where code changed), full gate green, one commit, one ledger row.", ""])


def swap(text, old, new):
    if old not in text:
        sys.exit(f"preamble text not found: {old[:60]}")
    return text.replace(old, new)


def main():
    pk = {"A": set(), "B": set()}
    for lane, keys in (("A", LANE_A), ("B", LANE_B)):
        for k in keys:
            pk[lane].update(p.split("/")[2] for p in ITEMS[k][2] if p.startswith("src/ectt/"))
    if pk["A"] & pk["B"]:
        sys.exit(f"overlap {pk['A'] & pk['B']}")
    for lane, keys in (("A", LANE_A), ("B", LANE_B)):
        text = prev.PREAMBLE.format(
            lane=lane, lc=lane.lower(),
            ledger=f"docs/glm-night/overnight-{DAY}/LANE_{lane}_LEDGER.md",
            sp=f"docs/glm-night/overnight-{DAY}/SECOND_PASS_{lane}.md")
        text = text.replace("20261119", DAY).replace(f"glm-night/{DAY}-plan", "main")
        text = text.replace(f"wt-night-{lane.lower()}", f"wt-night-04{lane.lower()}")
        text = swap(text, "Baseline at the branch point (local `main` 353b9b4): 970 passed, 4 skipped;",
                    f"Baseline at the branch point (local `main` {BASE}): {PASSED};")
        text = swap(text, "Item N00 is the only exception for `design/`.", "No item may edit `design/`.")
        text = swap(text,
                    "Stop starting new items when your lane's cumulative reaches 1,450k tokens OR the local time reaches 05:30, whichever comes first.",
                    "Stop starting new items when the ZAI usage counter shows your lane has used 1,450k tokens (if there is no counter, ignore this token limit) OR the local time reaches 05:30, whichever comes first.")
        text = swap(text, "Open: ADR-003, ADR-004, ADR-005, ADR-007, SRS-Q2, SRS-Q9, PR #4.",
                    f"{OWNER} {DOCKER} {OPEN} Before using `xfail`, run the test without it and confirm it fails for "
                    "the stated reason.")
        total = sum(ITEMS[k][3] for k in keys)
        parts = [block(i, lane, k) for i, k in enumerate(keys, 1)]
        (HERE / f"LANE_{lane}_queue.md").write_text(
            text + "\n".join(parts) + f"\n## End\nListed total {total}k tokens.\n", encoding="utf-8")
        print(lane, total, len(keys))


if __name__ == "__main__":
    main()

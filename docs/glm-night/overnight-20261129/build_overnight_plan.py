"""Generate the 2026-11-29 queues (findings of the real-compiler check). Regenerate, do not edit outputs."""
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

DAY = "20261129"
BASE = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, cwd=HERE).stdout.strip()
PASSED = "4212 passed, 6 skipped, 2 xfailed"

OWNER = ("Owner answers, quoted: MC/DC is 'Masking + document gap'; a GCC older than 14 is 'Say not available'; "
         "'GCC only'; compiler 'Docker gcc:14'.")
DOCKER = ("A real GCC 14.4.0 is available ONLY as the local Docker image `gcc:14`: "
          "`MSYS_NO_PATHCONV=1 docker run --rm --network none -v <absolute temp dir>:/w gcc:14 sh -c '...'`. Never pull "
          "images, never install a compiler, never mount anything but a new temp directory holding copies, never put a "
          "delete command inside the container script (use a fresh directory instead). The test suite must not need "
          "Docker: commit captured output as fixtures with the commands used. If Docker is not running, record "
          "`SKIPPED (docker)` for items that need it.")
OPEN = ("Open owner decisions, never decide them: how incomplete -O2 MC/DC counts are treated; which mechanism replaces "
        "the call-wrap seam; MC/DC sections in PDF and text reports; the JUnit hostname digest; ADR-007; SRS-Q9.")
DOC = " Record what was done in docs/verification/{wp}.md in the style of the existing notes."

# key -> (title, goal, allowed paths, est k)
ITEMS = {
    "A1": ("Top-level const and volatile in the analysis model",
        "docs/verification/WP-GEN-compile-check-analysis.md open finding 1: `const int g;` or `volatile u16 s;` makes the "
        "harness declare an extern without the qualifier and GCC refuses it. Record top-level const/volatile for globals "
        "and parameters (schema 1.7 with a new schema file; update every consumer that pins 1.6, ectt.mig included), use "
        "it in generation, and compile qualified globals and parameters with -Wall -Wextra -Werror. Tests: const, "
        "volatile, both, pointer-to-const versus const pointer, older documents still read.",
        ["src/ectt/ana/", "src/ectt/gen/", "src/ectt/mig/", "tests/ana/", "tests/gen/", "tests/mig/",
         "docs/reference/", "docs/verification/WP-GEN-compile-check-analysis.md"], 200),
    "A2": ("By-value struct, union, enum and anonymous types without headers=",
        "Open finding 3 of the same note: without headers= these cannot be generated. Emit the needed type definitions "
        "from the analysis model, or refuse each unsupported type by name; never emit C that does not compile. Compile "
        "the shapes unit with GCC. Tests: nested struct, union, enum, anonymous member, refusal case.",
        ["src/ectt/gen/", "tests/gen/", "docs/verification/WP-GEN-compile-check-analysis.md"], 200),
    "A3": ("Make generated cases call the unit under test",
        "Check whether a generated harness actually calls the unit under test and compares its result. Where it does "
        "not, wire it so that one passing and one deliberately failing case report pass and fail when compiled and run "
        "with GCC. Say in the ledger exactly what was already working before you changed anything. Use no downloaded "
        "framework sources: a minimal local stand-in header is allowed and must be named as such.",
        ["src/ectt/gen/", "tests/gen/", "docs/verification/WP-GEN-compile-check-analysis.md"], 220),
    "A4": ("Show per-decision MC/DC detail in reports produced from the command line",
        "render_html accepts MC/DC results but no caller passes them. Pass the McdcResult from the coverage-run path "
        "into render_html so a command-line run can write an HTML report with per-decision detail. Do not change PDF or "
        "text reports (owner decision). Tests: report with MC/DC, unavailable reason shown, no MC/DC requested.",
        ["src/ectt/cli/", "tests/cli/"], 150),
    "A5": ("Fold coverage-run and the cbt commands into the default catalogue",
        "The coverage-run and cbt-* operations register through their own catalogue extensions. Fold them into "
        "default_catalogue (src/ectt/api) so they publish like every other operation, and give the parser per-command "
        "arguments from the catalogue. Keep names, arguments and exit codes unchanged. Tests: one catalogue, public "
        "surface, each command still parses as before.",
        ["src/ectt/api/", "src/ectt/cli/", "tests/api/", "tests/cli/", "docs/reference/"], 160),
    "B1": ("Settle the two MC/DC corpus disagreements",
        "tests/cov/test_mcdc_corpus.py keeps `coupled` and `divergent` as strict xfail because GCC disagrees with the "
        "hand-computed values. Re-derive each by hand from the masking rules, step by step, in tests/cov/corpus/README.md. "
        "Only if the derivation shows the hand value was wrong, correct it and remove the xfail, keeping the old value "
        "and why it was wrong. If it shows GCC differs from masking MC/DC, keep the xfail and record that as a finding "
        "with a second-pass row. Never change an expectation just to match.",
        ["tests/cov/"], 100),
    "B2": ("Study MC/DC records at -O2",
        "With Docker, compare condition records at -O0 and -O2 over the corpus and the polarity fixtures: which "
        "decisions vanish, move line, or change true/false direction. Tests pin what is observed. Write the findings and "
        "the options for the owner in docs/proposals/mcdc-O2-DRAFT.md. Change no product behaviour." ,
        ["tests/cov/", "docs/proposals/mcdc-O2-DRAFT.md"], 130),
    "B3": ("Condition direction on more C shapes",
        "Direction handling (`negated`, ternary unknown) was verified on small cases. With Docker, try nested "
        "ternaries, `!` around macros, `x == 0` / `!= 0` chains, `!!` in loops, switch inside conditions, bool and "
        "pointer conditions, each called once with known values. Any case where ectt.cov reports a direction that is not "
        "the real value is a bug: add the fixture and make cov report unknown (None) unless the rule is certain.",
        ["src/ectt/cov/", "tests/cov/"], 160),
    "B4": ("Update the DRAFT user pages for MC/DC and the new commands",
        "Check every page in docs/user/ against the code and fix what is out of date, especially coverage, MC/DC, "
        "thresholds and the command list. Keep the DRAFT marks. Describe only what exists. Keep the page tests green.",
        ["docs/user/", "tests/core/"], 130),
    "B5": ("Mutation-style tests for thresholds and report rendering",
        "Tests only. Hand-written mutants in a temp copy of src/ectt/cov, src/ectt/rep and src/ectt/prj for the MC/DC "
        "thresholds and report code; add tests for survivors. Report to "
        "docs/glm-night/overnight-20261129/mutation-mcdc-thresholds.md. No src/ edits.",
        ["tests/cov/", "tests/rep/", "tests/prj/", "docs/glm-night/overnight-20261129/"], 130),
}
LANE_A = ["A1", "A2", "A3", "A4", "A5"]
LANE_B = ["B1", "B3", "B2", "B4", "B5"]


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
        text = text.replace(f"wt-night-{lane.lower()}", f"wt-night-29{lane.lower()}")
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

# Plan: keep spaces in assertion, expected and actual values (#476)

Status: plan only. No code until the owner approves the open questions at the end.

Requirement: TOOL-EXE-020 (failures identify the assertion, expected value, actual value and source location).

## 1. Cause

`ectt_write_token` in `src/ectt/gen/protocol.py` writes every byte `<= 0x20` and `0x7f` as `_`. The host reader (`_parse_result_stream`, `src/ectt/exh/runner.py`) splits lines on whitespace and keeps the tokens as they are. A real `_` cannot be told apart from a replaced space, so the window and reports cannot repair this on the reading side.

## 2. The main risk: existing harnesses

The runtime block is part of the fixed text that `write_harness_and_stubs` (`src/ectt/gen/harness_run.py`) compares. **Any edit to `RESULT_PROTOCOL_BLOCK` makes every untouched existing harness be refused as `existing_edited_file`**, with the message "was edited outside its user regions". That message would be false. In the window, a refused `generate-harness` with a harness on disk goes on to `build-run` with the old harness (`can_build_anyway`). If the cases did not change, it runs and still shows `_`; if they did, it stops with `test_cases_changed`.

So the encoder change, the old-harness detection and the upgrade path must ship together.

There is no old-version detection today. `existing_edited_file` is only a text comparison. The harness header records a tool version, but `generate-harness` never passes one, so it is always the default `0.1.0`.

## 3. Design

### 3.1 Encoding (version 2)

Applies to the `assertion`, `expected`, `actual` and `file` tokens.

- A byte `<= 0x20`, `>= 0x7f`, or the backslash itself is written as `\HH` (two upper-case hex digits). A space is `\20`, a backslash `\5C`.
- An empty or null value stays `-`, as today. An empty value and a literal `-` both show as `-`.
- The hex digits are masked to two nibbles (`& 15`). The scheme assumes 8-bit characters.
- `test_id` and `outcome` keep the current rule. The host matches test ids against allocated names.
- Backslash rather than `%`: a user's own `ECTT_STREAM_WRITE` may pass the text to a printf-style function, and `%HH` would put a `%` in place of every space. A literal `%` in a value is still sent as it is, one character per write, as today.
- The C stays C89 and needs no extra header (hex digits from a string constant).

Escaping bytes `>= 0x80` also fixes a related fault seen while checking: a non-breaking space in a value splits the line today and raises `MalformedResultStreamError` (reproduced).

### 3.2 Version marker in the stream

The reader must not guess: a version 1 value may contain text that looks like an escape, and `run_harness` sees only an executable, not its source.

`ectt_report_failure` writes the line `ECTT-ENCODING 2` before each `FAILURE` line. It is stateless, so it works with one process per test (`run_isolated`) and adds no harness state. The current reader ignores unknown lines.

`src/ectt/bld/hostbuild.py` `_TRANSPORT_HEADER` is part of the protocol: it adds a newline before a write only when the text is exactly `RESULT ` or `FAILURE `. Add the marker literal there, or unit output without a newline swallows the marker.

### 3.3 Reader

- A marker applies to the next non-blank line only.
- A marked `FAILURE` line is decoded; an unmarked one is kept exactly as today. **A `_` is never turned into a space.**
- The four encoded tokens of a marked line may hold only the bytes 0x21 to 0x7E; anything else raises `MalformedResultStreamError`. `test_id` is not restricted (a hand-written test name may be non-ASCII).
- An unknown version number, or a marked token with a malformed escape, raises `MalformedResultStreamError`.
- Decode the space, the backslash and every character of valid UTF-8 for which `str.isprintable()` is true. Control characters, invalid UTF-8 and other non-printable characters (including non-breaking and ideographic spaces, bidirectional overrides and zero-width joiners) stay as visible `\HH`, one per byte. `isprintable()` follows the Unicode version of the running Python. Harness output is untrusted, and decoded newlines or ESC must not reach the console, table cells or report writers (the XML renderer refuses illegal characters outright).
- If a decoded value is blank (only spaces), keep the escaped form. This applies to all four tokens: `finalize_result` refuses a blank assertion, expected value, actual value or file, and keeping `\20` avoids changing that rule or the archive format.
- There is no length limit and the writer needs no buffer; a token grows to at most three times its size.
- Known ambiguity: a visible escape looks the same as real text with those characters (a value holding backslash, `0`, `A` reads like a kept newline). It affects display only.

### 3.4 Consumers

| Consumer | Change |
|---|---|
| `exh/runner.py` | marker and decoding (the only parser of these lines found in `src`, `tools` and `spikes`) |
| `bld/hostbuild.py` | marker literal in the transport header |
| `rep/tree.py` | `_as_reported` and `_find_reported` match a reported `file` against project paths by applying the version 1 rule (blank to `_`) to both sides, and turn `\` into `/`. Decoded spaces still match because both sides are changed, and version 1 harnesses need the rule, so keep it; update the docstring ("as the harness prints it"). **Known limit (a regression):** a path with a character left as `\HH` no longer matches. Characters the reader splits on (non-breaking space and the like) fail today anyway, but a zero-width joiner, a bidirectional mark or a control character matches today and would lose its source location. If that matters, `rep/tree.py` must also compare after applying the display escaping to the candidate path (not proposed here) |
| `gui/treepanel.py` | only for the upgrade prompt (section 4) |
| `gen/testbody.py` | none in code; its C expressions now reach the reader with their spaces |
| `gui/results.py`, failure text in `rep/tree.py`, report renderers, `rep/from_archive.py` | none expected: they take the strings from the record. `rep/schema/open-result-1.0.schema.json` types them as plain strings (no pattern or length) |
| `cbt/compare.py` | none: it compares outcomes, not values |
| `ext/inventory.py` | `classify_target_failure` has no caller in `src` or `tools`. If it is ever fed this stream, `watchdog\20reset` would match its watchdog pattern where `watchdog_reset` does not |
| `sec/untrusted.py`, `ext/channels.py` | not affected: they read a different protocol (`PASS`, `FAIL`, `ERROR`, `TIMEOUT`, `LOG`) |
| `mig/existing_suites.py` | not affected (Unity and cmocka output) |
| `cov/baremetal.py` | none: `parse_dump` already refuses any text outside a dump frame, `RESULT` lines included, so the marker adds no new failure |

## 4. Detecting and upgrading an old harness

**Detection.** Keep the version 1 block text frozen in the generator. When the fixed-text comparison fails, build the generated text with the version 1 block in place of the new one and compare again:

- equal: an unedited old harness (outdated protocol).
- not equal: `existing_edited_file`, as today.

The existing file is never edited for the comparison: compare the two `_fixed_text` results (canonical text, user regions emptied). To keep version 1, put the old block into `harness.source` **before** `regenerate()` inserts the user regions, so user text is never rewritten.

A frozen block is preferred over markers or line ranges, because the version 1 block has no end marker. The new block's comment becomes `ectt:result-protocol 2`, so later versions are easy to identify.

**Without consent: regenerate, but keep the version 1 block.** `generate-harness` updates the cases of an unedited old harness as it does today, writes it with the version 1 block, and reports `protocol_outdated: true` in its summary. Refusing instead would break every old harness at the next case edit (`build-run` stops with `test_cases_changed`) and would break scripts that call `generate-harness`.

**Upgrade, only with consent. Never a silent protocol change.**

- CLI: `generate-harness --upgrade-harness` writes the version 2 block. `regenerate()` already keeps user regions byte-for-byte. Edited harnesses stay refused, and nothing is written on refusal.
- Window: when the summary says the protocol is outdated, ask yes/no and name the file. Yes reruns with the flag. No keeps the old protocol; cases still update and values still show `_`. This is new wiring in `gui/treepanel.py`: today `_take_output` only prints the command's output and `_step_finished` goes straight on, so the panel must read the JSON summary and hold the queue while it asks.
- Not covered by detection: the window runs no `generate-harness` when there is no analysis or the stubs are hand-made (`gui/treemodel.py`), and `build-run` alone reports nothing. Those users see `_` with no hint until they run `generate-harness`.
- Docs: `docs/reference/generate-harness.md`, `docs/user/commands.md` (`tests/core/test_user_docs.py` fails without the option row), the header comment of the protocol block and the module docstring of `gen/protocol.py`, `docs/verification/WP-EXH-01-analysis.md` (protocol definition), `docs/verification/WP-GEN-compile-check-analysis.md` (describes `ectt_write_token`).
- Wiring: the argument in `api/catalogue.py`, the summary field, and the strings in `core/text.py`.

**Side effect to tell the user.** Results of hand-written tests are bound to the SHA-256 of `harness.c`, so they become stale after the upgrade and must be run again. Generated-case results are bound to the case digest and stay valid, still showing their old `_` text until rerun.

## 5. Compatibility

| Harness | Engine | Result |
|---|---|---|
| old | old | unchanged |
| old | new | same as today, `_` shown. Runs and regenerates without upgrade |
| new | new | real text shown (non-printable characters as `\HH`) |
| new | old | same outcomes (marker ignored, seven tokens per line), but values show raw `\20`. A `file` path with backslashes, spaces or non-ASCII characters shows `\5C`, `\20` or `\C3\A9` and does not open from the window. The old `generate-harness` refuses a new harness as `existing_edited_file`, with the same misleading "edited" message |

Old `results.json` files and archived reports are not rewritten. The lost spaces cannot be recovered.

## 6. Acceptance criteria

1. A failed check with expected `a b_c` shows `a b_c` in the window and in reports.
2. A stream from an unmarked (version 1) harness parses to the same records as before, including values containing `\` or `%`.
3. With the host transport, unit output without a newline cannot swallow the marker. A user-defined `ECTT_STREAM_WRITE` adds no newline, so a swallowed marker there shows raw `\20`.
4. No value can change the number of fields on a line, and no control character from a marked line reaches a record. (Unmarked lines are unchanged: they can carry, for example, ESC or a bidirectional override today.)
5. A blank value does not fail the run.
6. An unedited old harness regenerates with its version 1 block and is reported as outdated; with consent it is upgraded. User regions are byte-identical in both.
7. An edited old harness is still refused with `existing_edited_file`, with or without the flag.
8. The generated harness compiles with `gcc -std=c99 -Wall -Wextra -Werror`, and its captured output parses to the expected text.

## 7. Tests

Change in `tests/gen/test_protocol.py`:

- `_token` and `_emit` helpers (new rule, marker line)
- `_shape`: its pattern only recognises `ectt_write_token(...)`, so a new value writer must be added to it or the six-token test breaks
- `test_whitespace_in_values_becomes_underscores_so_the_line_still_has_seven_tokens`
- `test_empty_values_become_a_dash_and_line_zero_becomes_one`
- `test_token_and_number_helpers_in_c_match_the_documented_rules`
- `test_every_character_the_reader_splits_on_is_written_as_an_underscore`

Add:

| File | Test |
|---|---|
| `tests/gen/test_protocol.py` | `test_every_byte_value_round_trips_or_stays_a_visible_escape` |
| `tests/exh/test_runner.py` | `test_an_unmarked_failure_line_is_kept_exactly_as_written` |
| `tests/exh/test_runner.py` | `test_a_blank_value_does_not_fail_the_run` |
| `tests/exh/test_runner.py` | `test_an_unknown_encoding_version_is_a_named_error` |
| `tests/exh/test_result_stream_hostile.py` | `test_a_malformed_escape_is_a_named_protocol_error` |
| `tests/exh/test_result_stream_hostile.py` | `test_escaped_control_characters_never_reach_a_record` |
| `tests/exh/test_result_stream_hostile.py` | `test_a_marked_token_with_a_byte_outside_printable_ascii_is_refused` |
| `tests/bld/test_hostbuild.py` | `test_the_encoding_marker_starts_its_own_line_after_unterminated_output` |
| `tests/bld/test_hostbuild.py` | `test_compiled_values_with_spaces_and_non_ascii_parse_to_the_same_text` |
| `tests/cli/test_generate_harness.py` | `test_an_unedited_old_harness_keeps_its_protocol_and_is_reported_as_outdated` |
| `tests/cli/test_generate_harness.py` | `test_upgrade_keeps_user_regions_byte_for_byte` |
| `tests/cli/test_generate_harness.py` | `test_an_edited_old_harness_is_refused_even_with_upgrade` |
| `tests/gui/test_window.py` | `test_an_outdated_harness_is_upgraded_only_after_yes` |

Also extend `test_failures_lead_to_their_source` in `tests/cli/test_run_results.py`: it already builds with real GCC in folders named `my project` and `prøj é`, so it can check a value with spaces (criterion 1, in the tree) and the source location of a decoded path.

| Criterion | Proved by |
|---|---|
| 1 | the extended `test_failures_lead_to_their_source` (tree data). Display in the window and in report files is not tested separately |
| 2 | `test_an_unmarked_failure_line_is_kept_exactly_as_written` |
| 3 | `test_the_encoding_marker_starts_its_own_line_after_unterminated_output` |
| 4 | the two control-character tests and the byte round trip |
| 5 | `test_a_blank_value_does_not_fail_the_run` |
| 6 | the outdated and upgrade tests |
| 7 | `test_an_edited_old_harness_is_refused_even_with_upgrade` (also assert the refusal without the flag) |
| 8 | `test_compiled_values_with_spaces_and_non_ascii_parse_to_the_same_text` with `-Werror`, plus the `gcc:14` capture |

The emitter in `tests/gen/test_protocol.py` only mirrors the C by reading its text. Real execution comes from the tests that use `gcc` on `PATH` (`tests/bld/test_hostbuild.py`, `tests/cli/test_build_run*.py`, `tests/cli/test_run_results.py`); they are skipped without it. None of them passes `-Werror` today; the new `test_hostbuild.py` test can pass `-std=c99 -Wall -Wextra -Werror` as `cflags`, which automates most of criterion 8. The version 2 capture still needs one `gcc:14` run (official image, as in `tests/gen/fixtures/gcc14/README.md`). Keep the capture `uut-cases-run.txt` as the version 1 sample and add a version 2 capture whose values contain spaces.

## 8. Open questions for the owner

1. **Upgrade form.** A flag on `generate-harness` (proposed) or a separate `migrate-harness` command?
2. **Without consent.** Keep the version 1 block and report it (proposed), or refuse with a `harness_protocol_outdated` reason until the user upgrades?
3. **Older blocks.** `protocol.py` has three commits, so earlier block texts exist. Is it enough to upgrade only the latest version 1 text? The three commits have three different block texts; harnesses from the two earlier ones are already refused today and would stay `existing_edited_file`.
4. **Window.** Is a yes/no prompt wanted in the first delivery, or only a message with the CLI command? If a prompt: one per unit, or one per run?
5. **`file` token.** It is included because a path with a space is mangled the same way. The issue's symptom names only the three values. Agree?
6. **Non-printable characters.** Stay as visible `\HH` (proposed), or decode tab and newline? The same rule covers zero-width joiners, which show correctly today (Indic and Persian text, some emoji) and would show as `\E2\80\8D`. Should joiners be decoded too?
7. **Blank values.** Show the escaped form (proposed; it looks the same as a real value of backslash-20), or allow blank values in `finalize_result`? The second needs a decision on archive compatibility, because older engines refuse blank values.
8. **New harness with old engine.** Is raw `\20` acceptable there, or must old engines be ruled out (for example by a minimum version note in the release)?

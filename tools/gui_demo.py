"""Build the "brake-ecu" demo project used for GUI screenshots.

``python tools/gui_demo.py FOLDER`` writes five small C units, one environment, an analysis file and
48 test cases into the empty FOLDER, through the engine's own commands. When the tests are run,
45 pass, 2 fail and 1 times out: the units hold deliberate bugs.
"""

from __future__ import annotations

import argparse
import io
import json
import shutil
import tempfile
from pathlib import Path
from typing import Any

from ectt.cli.dispatch import run
from ectt.tcm.datacases import (
    DataDrivenTestCase,
    TestCaseExpected,
    TestCaseInputs,
    TestCasesFile,
    refresh_digest,
    save_test_cases_file,
)

__all__ = ["main", "make_demo"]

ENVIRONMENT = "host-gcc"

# The harness includes "src/<unit>.h", so every unit needs a header.
SOURCES: dict[str, tuple[str, str]] = {
    "crc16": (
        """\
uint16_t crc16_update(uint16_t crc, uint8_t byte);
uint16_t crc16_word(uint32_t word, uint8_t length);
uint8_t crc16_check(uint32_t word, uint8_t length, uint16_t expected);
""",
        """\
/* CRC-16/CCITT-FALSE: polynomial 0x1021, initial value 0xFFFF. */
uint16_t crc16_update(uint16_t crc, uint8_t byte)
{
    uint8_t bit;

    crc ^= (uint16_t)((uint16_t)byte << 8);
    for (bit = 0u; bit < 8u; bit++) {
        if ((crc & 0x8000u) != 0u) {
            crc = (uint16_t)((crc << 1) ^ 0x1021u);
        } else {
            crc = (uint16_t)(crc << 1);
        }
    }
    return crc;
}

/* CRC over the lowest `length` bytes of `word`, most significant first. */
uint16_t crc16_word(uint32_t word, uint8_t length)
{
    uint16_t crc = 0xFFFFu;

    if (length > 4u) {
        length = 4u;
    }
    while (length > 0u) {
        length--;
        crc = crc16_update(crc, (uint8_t)(word >> (8u * length)));
    }
    return crc;
}

uint8_t crc16_check(uint32_t word, uint8_t length, uint16_t expected)
{
    return (crc16_word(word, length) == expected) ? 1u : 0u;
}
""",
    ),
    "brake_ctrl": (
        """\
#define BRAKE_MODE_OFF 0u
#define BRAKE_MODE_NORMAL 1u
#define BRAKE_MODE_EMERGENCY 2u

extern uint16_t g_brake_activations;

uint8_t brake_cmd(uint16_t speed_kmh, uint8_t mode);
uint16_t brake_distance_m(uint16_t speed_kmh);
""",
        """\
uint16_t g_brake_activations = 0u;

/* Brake pressure in percent. Emergency braking gives full pressure from 120 km/h. */
uint8_t brake_cmd(uint16_t speed_kmh, uint8_t mode)
{
    uint8_t pressure = 0u;

    if ((mode == BRAKE_MODE_OFF) || (speed_kmh == 0u)) {
        return 0u;
    }
    if (mode == BRAKE_MODE_EMERGENCY) {
        pressure = (speed_kmh > 120u) ? 100u : 80u;
    } else if (mode == BRAKE_MODE_NORMAL) {
        pressure = (speed_kmh > 60u) ? 40u : 25u;
    } else {
        return 0u;
    }
    g_brake_activations++;
    return pressure;
}

uint16_t brake_distance_m(uint16_t speed_kmh)
{
    if (speed_kmh > 300u) {
        speed_kmh = 300u;
    }
    return (uint16_t)(((uint32_t)speed_kmh * speed_kmh) / 200u);
}
""",
    ),
    "can_rx": (
        """\
extern uint16_t g_rx_count;
extern uint16_t g_rx_errors;

uint8_t can_rx_check_dlc(uint8_t dlc);
uint8_t can_rx_accept_id(uint16_t id);
uint8_t can_rx_frame(uint16_t id, uint8_t dlc);
""",
        """\
uint16_t g_rx_count = 0u;
uint16_t g_rx_errors = 0u;

/* Classical CAN: a data length code above 8 is invalid. */
uint8_t can_rx_check_dlc(uint8_t dlc)
{
    return (dlc <= 15u) ? 1u : 0u;
}

uint8_t can_rx_accept_id(uint16_t id)
{
    if ((id >= 0x7E0u) && (id <= 0x7E7u)) {
        return 1u;
    }
    return (id == 0x7DFu) ? 1u : 0u;
}

uint8_t can_rx_frame(uint16_t id, uint8_t dlc)
{
    if ((can_rx_accept_id(id) == 0u) || (can_rx_check_dlc(dlc) == 0u)) {
        g_rx_errors++;
        return 0u;
    }
    g_rx_count++;
    return 1u;
}
""",
    ),
    "nvm_store": (
        """\
#define NVM_BLOCKS 16u

extern uint16_t g_nvm_writes;

uint8_t nvm_block_valid(uint8_t block);
uint16_t nvm_block_address(uint8_t block);
uint8_t nvm_wait_ready(uint8_t block);
uint8_t nvm_store(uint8_t block, uint8_t value);
""",
        """\
uint16_t g_nvm_writes = 0u;

uint8_t nvm_block_valid(uint8_t block)
{
    return (block < NVM_BLOCKS) ? 1u : 0u;
}

uint16_t nvm_block_address(uint8_t block)
{
    if (nvm_block_valid(block) == 0u) {
        return 0xFFFFu;
    }
    return (uint16_t)(0x0800u + ((uint16_t)block * 64u));
}

/* Returns 1 when the block can be written. Block 0xFF never becomes ready: there is no time-out. */
uint8_t nvm_wait_ready(uint8_t block)
{
    volatile uint8_t busy = (block == 0xFFu) ? 1u : 0u;

    while (busy != 0u) {
    }
    return nvm_block_valid(block);
}

uint8_t nvm_store(uint8_t block, uint8_t value)
{
    if ((nvm_wait_ready(block) == 0u) || (value == 0xFFu)) {
        return 0u;
    }
    g_nvm_writes++;
    return 1u;
}
""",
    ),
    "diag_uds": (
        """\
#define UDS_SESSION_DEFAULT 1u
#define UDS_SESSION_PROGRAMMING 2u
#define UDS_SESSION_EXTENDED 3u

extern uint8_t g_session;

uint8_t uds_session_control(uint8_t session);
uint8_t uds_security_key(uint8_t seed);
uint8_t uds_check_length(uint8_t service, uint8_t length);
""",
        """\
uint8_t g_session = UDS_SESSION_DEFAULT;

/* Returns 0 on success, otherwise a UDS negative response code. */
uint8_t uds_session_control(uint8_t session)
{
    if ((session < UDS_SESSION_DEFAULT) || (session > UDS_SESSION_EXTENDED)) {
        return 0x12u;
    }
    if ((session == UDS_SESSION_PROGRAMMING) && (g_session == UDS_SESSION_DEFAULT)) {
        return 0x7Eu;
    }
    g_session = session;
    return 0u;
}

uint8_t uds_security_key(uint8_t seed)
{
    return (uint8_t)((seed ^ 0x5Au) + 1u);
}

uint8_t uds_check_length(uint8_t service, uint8_t length)
{
    switch (service) {
    case 0x10u:
    case 0x11u:
        return (length == 2u) ? 0u : 0x13u;
    case 0x22u:
        return ((length >= 3u) && ((length % 2u) == 1u)) ? 0u : 0x13u;
    case 0x3Eu: /* tester present: no test yet, so the coverage view has a gap to show */
        return (length == 2u) ? 0u : 0x13u;
    default:
        return 0x11u;
    }
}
""",
    ),
}

# unit: (case name, function, parameters, expected return[, globals before, globals after])
CASES: dict[str, list[tuple[Any, ...]]] = {
    "crc16": [
        ("tc_empty", "crc16_word", {"word": 0, "length": 0}, 0xFFFF),
        ("tc_zero_byte", "crc16_word", {"word": 0, "length": 1}, 0xE1F0),
        ("tc_two_bytes", "crc16_word", {"word": 0x1234, "length": 2}, 0x0EC9),
        ("tc_four_bytes", "crc16_word", {"word": 0xDEADBEEF, "length": 4}, 0x4097),
        ("tc_length_clamped", "crc16_word", {"word": 0x31323334, "length": 9}, 0x5349),
        ("tc_update_letter", "crc16_update", {"crc": 0xFFFF, "byte": 0x41}, 0xB915),
        ("tc_update_ff", "crc16_update", {"crc": 0xFFFF, "byte": 0xFF}, 0xFF00),
        ("tc_check_match", "crc16_check", {"word": 0x22F190, "length": 3, "expected": 0x8773}, 1),
        ("tc_check_mismatch", "crc16_check", {"word": 0x22F190, "length": 3, "expected": 0}, 0),
    ],
    "brake_ctrl": [
        ("tc_off", "brake_cmd", {"speed_kmh": 100, "mode": 0}, 0),
        ("tc_standstill", "brake_cmd", {"speed_kmh": 0, "mode": 2}, 0),
        ("tc_normal_slow", "brake_cmd", {"speed_kmh": 30, "mode": 1}, 25),
        ("tc_normal_fast", "brake_cmd", {"speed_kmh": 90, "mode": 1}, 40,
         {"g_brake_activations": 4}, {"g_brake_activations": 5}),
        ("tc_emergency_slow", "brake_cmd", {"speed_kmh": 50, "mode": 2}, 80),
        ("tc_overspeed", "brake_cmd", {"speed_kmh": 180, "mode": 2}, 100),
        ("tc_emergency_at_limit", "brake_cmd", {"speed_kmh": 120, "mode": 2}, 100),
        ("tc_unknown_mode", "brake_cmd", {"speed_kmh": 80, "mode": 7}, 0),
        ("tc_distance_zero", "brake_distance_m", {"speed_kmh": 0}, 0),
        ("tc_distance_city", "brake_distance_m", {"speed_kmh": 50}, 12),
        ("tc_distance_clamped", "brake_distance_m", {"speed_kmh": 500}, 450),
    ],
    "can_rx": [
        ("tc_dlc_zero", "can_rx_check_dlc", {"dlc": 0}, 1),
        ("tc_dlc_max", "can_rx_check_dlc", {"dlc": 8}, 1),
        ("tc_dlc_too_long", "can_rx_check_dlc", {"dlc": 15}, 0),
        ("tc_dlc_far_too_long", "can_rx_check_dlc", {"dlc": 64}, 0),
        ("tc_id_physical_low", "can_rx_accept_id", {"id": 0x7E0}, 1),
        ("tc_id_functional", "can_rx_accept_id", {"id": 0x7DF}, 1),
        ("tc_id_foreign", "can_rx_accept_id", {"id": 0x123}, 0),
        ("tc_id_above_range", "can_rx_accept_id", {"id": 0x7E8}, 0),
        ("tc_frame_counted", "can_rx_frame", {"id": 0x7E0, "dlc": 8}, 1, {"g_rx_count": 2}, {"g_rx_count": 3}),
        ("tc_frame_rejected", "can_rx_frame", {"id": 0x100, "dlc": 8}, 0, {}, {"g_rx_errors": 1}),
    ],
    "nvm_store": [
        ("tc_first_block_valid", "nvm_block_valid", {"block": 0}, 1),
        ("tc_block_past_end", "nvm_block_valid", {"block": 16}, 0),
        ("tc_address_first", "nvm_block_address", {"block": 0}, 0x0800),
        ("tc_address_last", "nvm_block_address", {"block": 15}, 0x0BC0),
        ("tc_address_invalid", "nvm_block_address", {"block": 40}, 0xFFFF),
        ("tc_ready", "nvm_wait_ready", {"block": 3}, 1),
        ("tc_ready_timeout", "nvm_wait_ready", {"block": 255}, 0),
        ("tc_store_ok", "nvm_store", {"block": 2, "value": 7}, 1, {}, {"g_nvm_writes": 1}),
        ("tc_store_erased_value", "nvm_store", {"block": 2, "value": 255}, 0, {}, {"g_nvm_writes": 0}),
    ],
    "diag_uds": [
        ("tc_extended_session", "uds_session_control", {"session": 3}, 0, {}, {"g_session": 3}),
        ("tc_session_zero", "uds_session_control", {"session": 0}, 0x12),
        ("tc_session_unknown", "uds_session_control", {"session": 9}, 0x12),
        ("tc_programming_refused", "uds_session_control", {"session": 2}, 0x7E, {}, {"g_session": 1}),
        ("tc_programming_allowed", "uds_session_control", {"session": 2}, 0, {"g_session": 3}, {"g_session": 2}),
        ("tc_security_key", "uds_security_key", {"seed": 0x10}, 0x4B),
        ("tc_length_session", "uds_check_length", {"service": 0x10, "length": 2}, 0),
        ("tc_length_read_even", "uds_check_length", {"service": 0x22, "length": 4}, 0x13),
        ("tc_service_unsupported", "uds_check_length", {"service": 0x99, "length": 2}, 0x11),
    ],
}


def _ectt(*argv: str) -> None:
    out, err = io.StringIO(), io.StringIO()
    code = run(list(argv), stdout=out, stderr=err)
    if code != 0:
        raise RuntimeError(f"ectt {argv[0]} exited {code}: {err.getvalue() or out.getvalue()}")


def _texts(values: dict[str, int]) -> dict[str, str]:
    return {name: str(value) for name, value in values.items()}


def _case(stem: str, name: str, function: str, parameters: dict[str, int], returned: int,
          before: dict[str, int] | None = None, after: dict[str, int] | None = None) -> DataDrivenTestCase:
    return refresh_digest(
        DataDrivenTestCase(
            case_id=f"{stem}.{name}",
            unit=f"src/{stem}.c",
            function=function,
            inputs=TestCaseInputs(parameters=_texts(parameters), global_inits=_texts(before or {})),
            expected=TestCaseExpected(return_value=str(returned), global_finals=_texts(after or {})),
            stubs=(),
        )
    )


def _write_sources(root: Path) -> None:
    (root / "src").mkdir()
    for stem, (declarations, body) in SOURCES.items():
        guard = f"{stem.upper()}_H"
        header = f"#ifndef {guard}\n#define {guard}\n\n#include <stdint.h>\n\n{declarations}\n#endif\n"
        (root / "src" / f"{stem}.h").write_text(header, encoding="utf-8", newline="\n")
        (root / "src" / f"{stem}.c").write_text(f'#include "src/{stem}.h"\n\n{body}', encoding="utf-8", newline="\n")


def _analyze(root: Path) -> Path:
    # analyze refuses an output inside the project, so it writes elsewhere and the file is copied in.
    with tempfile.TemporaryDirectory() as work:
        compdb = Path(work) / "compile_commands.json"
        compdb.write_text(
            json.dumps([
                {
                    "directory": str(root),
                    "file": f"src/{stem}.c",
                    "arguments": ["gcc", "-I", str(root), "-c", f"src/{stem}.c"],
                }
                for stem in SOURCES
            ]),
            encoding="utf-8",
        )
        output = Path(work) / "out"
        _ectt("analyze", "--compdb", str(compdb), "--root", str(root), "--output", str(output),
              "--system-headers-from", "gcc")
        return Path(shutil.copy(output / "analysis.json", root / "analysis.json"))


def make_demo(folder: Path) -> Path:
    """Build the demo project in an empty (or new) folder; return the analysis file."""
    root = folder.resolve()
    root.mkdir(parents=True, exist_ok=True)
    if any(root.iterdir()):
        raise ValueError(f"not an empty folder: {root}")
    _write_sources(root)
    _ectt("project-create", "--root", str(root), "--name", "brake-ecu", "--source-roots", '["src"]')
    _ectt("environment-create", "--root", str(root), "--name", ENVIRONMENT, "--toolchain", "gcc",
          "--target", "host", "--framework", "unity", "--coverage", "mcdc",
          "--sources", json.dumps([f"src/{stem}.c" for stem in SOURCES]))
    analysis = _analyze(root)
    (root / "tests").mkdir()
    for stem, cases in CASES.items():
        document = TestCasesFile(1, tuple(_case(stem, *case) for case in cases))
        save_test_cases_file(document, root / "tests" / f"{stem}.tests")
    return analysis


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build the brake-ecu demo project.")
    parser.add_argument("folder", type=Path, help="empty or new folder for the project")
    try:
        analysis = make_demo(parser.parse_args(argv).folder)
    except (ValueError, RuntimeError, OSError) as exc:
        print(exc)
        return 1
    print(analysis)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

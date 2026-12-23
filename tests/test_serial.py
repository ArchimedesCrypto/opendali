"""POSIX end-to-end test through pyserial, a PTY and the real bridge sketch."""

import asyncio
import os
import subprocess

import pytest
from opendali import SerialBus, Target
from test_knx import exercise


@pytest.mark.skipif(os.name != "posix", reason="requires POSIX PTY")
def test_serial_bridge(tmp_path):
    import pty

    binary = tmp_path / "bridge"
    for name in ["dali", "bus"]:
        subprocess.run(
            ["cc", "-std=c99", "-c", f"c/src/{name}.c", "-o", tmp_path / f"{name}.o"],
            check=True,
        )
    subprocess.run(
        [
            "c++",
            "-std=c++11",
            "-DARDUINO",
            "-Itests/arduino",
            "-Ic/src",
            "tests/arduino/bridge.cpp",
            tmp_path / "dali.o",
            tmp_path / "bus.o",
            "-o",
            binary,
        ],
        check=True,
    )
    replies = subprocess.check_output(
        [binary], input=b"WZZZZ\nX0011\nW12345678\n?\nR0360\n"
    )
    assert replies.splitlines() == [b"ERR INPUT"] * 3 + [b"OpenDALI/1", b"OK"]
    master, slave = pty.openpty()
    proc = subprocess.Popen([binary], stdin=master, stdout=master)
    try:
        with SerialBus(os.ttyname(slave), boot_delay=0) as bus:
            asyncio.run(exercise(bus))
            assert bus.exchange(Target("short", 1).command(0xA0), query=True) is None
    finally:
        os.close(slave)
        os.close(master)
        proc.terminate()
        proc.wait(timeout=5)

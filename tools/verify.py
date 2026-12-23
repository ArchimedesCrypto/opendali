"""Run the multi-language test suite on a prepared development or CI machine."""

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run(*args: str, cwd: str = "."):
    print(f"[{cwd}] {' '.join(args)}", flush=True)
    subprocess.run(args, cwd=ROOT / cwd, check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--uno", action="store_true", help="also compile both sketches and run simavr"
    )
    args = parser.parse_args()
    run(sys.executable, "-m", "pytest", "-q")
    run("cmake", "-S", ".", "-B", "build/native", "-DBUILD_TESTING=ON")
    run("cmake", "--build", "build/native", "--config", "Release")
    run("ctest", "-C", "Release", "--output-on-failure", cwd="build/native")
    run("cargo", "test", "--offline", cwd="rust")
    run("go", "test", "-race", "./...", cwd="go")
    run("go", "vet", "./...", cwd="go")
    run("lake", "build", cwd="lean")
    run("lake", "exe", "checkVectors", cwd="lean")
    if args.uno:
        for name in ("DeskLamp", "SerialBridge"):
            run(
                "arduino-cli",
                "compile",
                "--fqbn",
                "arduino:avr:uno",
                "--library",
                str(ROOT / "c"),
                "--output-dir",
                f"build/uno/{name}",
                f"c/examples/{name}",
            )
        run(
            "cc",
            "-Ic/src",
            "tests/uno.c",
            "c/src/dali.c",
            "-lsimavr",
            "-o",
            "build/test-uno",
        )
        run("build/test-uno", "build/uno/SerialBridge/SerialBridge.ino.elf")


if __name__ == "__main__":
    main()

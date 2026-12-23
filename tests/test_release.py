"""Catch drift between the independently distributable packages."""

import tomllib
from pathlib import Path

ROOT = Path(__file__).parents[1]


def test_standalone_sources():
    for directory in ("c", "go", "rust"):
        assert (ROOT / directory / "LICENSE").read_text() == (
            ROOT / "LICENSE"
        ).read_text()
    for folder in ("go/testdata", "rust/tests"):
        assert (ROOT / folder / "vectors.txt").read_text() == (
            ROOT / "tests/vectors.txt"
        ).read_text()


def test_versions():
    version = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]
    assert (
        tomllib.loads((ROOT / "rust/Cargo.toml").read_text())["package"]["version"]
        == version
    )
    assert (
        tomllib.loads((ROOT / "lean/lakefile.toml").read_text())["version"] == version
    )
    assert (
        f"version={version}" in (ROOT / "c/library.properties").read_text().splitlines()
    )
    assert f"VERSION {version} " in (ROOT / "CMakeLists.txt").read_text()

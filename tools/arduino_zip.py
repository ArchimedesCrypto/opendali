"""Build a sketchbook-ready library archive without caches or other project files."""

import tomllib
import zipfile
from pathlib import Path


def main():
    root = Path(__file__).resolve().parents[1]
    lib = root / "c"
    version = tomllib.loads((root / "pyproject.toml").read_text())["project"]["version"]
    archive = root / "dist" / f"OpenDALI-{version}-Arduino.zip"
    archive.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as out:
        for pattern in (
            "LICENSE",
            "README.md",
            "library.properties",
            "src/*.c",
            "src/*.h",
            "examples/*/*.ino",
        ):
            for path in sorted(lib.glob(pattern)):
                out.write(path, "OpenDALI/" + path.relative_to(lib).as_posix())
    print(archive)


if __name__ == "__main__":
    main()

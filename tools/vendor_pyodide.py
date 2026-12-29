#!/usr/bin/env python3
"""Copy the Pyodide runtime out of node_modules into web/vendor/pyodide.

The runtime is not committed: it is a 14 MB binary blob that belongs to a build
step, not to source control. Run this once after ``npm install``.

    npm install
    python3 tools/vendor_pyodide.py            # copy
    python3 tools/vendor_pyodide.py --check    # verify, non-zero exit if stale
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "node_modules" / "pyodide"
TARGET = ROOT / "web" / "vendor" / "pyodide"

REQUIRED = (
    "pyodide.js",
    "pyodide.mjs",
    "pyodide.asm.js",
    "pyodide.asm.wasm",
    "python_stdlib.zip",
    "pyodide-lock.json",
    "package.json",
)


def digest(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def pinned_version() -> str:
    manifest = json.loads((ROOT / "package.json").read_text(encoding="utf-8"))
    return manifest.get("dependencies", {}).get("pyodide", "")


def check() -> int:
    problems = []
    if not SOURCE.is_dir():
        problems.append(f"missing {SOURCE} — run `npm install` first")
    for name in REQUIRED:
        target = TARGET / name
        if not target.is_file():
            problems.append(f"missing {target.relative_to(ROOT)}")
        elif SOURCE.is_dir() and (SOURCE / name).is_file():
            if digest(SOURCE / name) != digest(target):
                problems.append(f"stale {target.relative_to(ROOT)} (differs from node_modules)")
    if problems:
        for problem in problems:
            print(f"FAIL {problem}", file=sys.stderr)
        return 1
    print(f"OK pyodide {pinned_version()} vendored into {TARGET.relative_to(ROOT)}")
    return 0


def copy() -> int:
    if not SOURCE.is_dir():
        print(
            f"error: {SOURCE} not found.\n"
            "Run `npm install` (needs registry access) and then this script again.",
            file=sys.stderr,
        )
        return 1
    TARGET.mkdir(parents=True, exist_ok=True)
    total = 0
    for name in REQUIRED:
        source = SOURCE / name
        if not source.is_file():
            print(f"error: {source} is missing from the pyodide package", file=sys.stderr)
            return 1
        shutil.copyfile(source, TARGET / name)
        size = source.stat().st_size
        total += size
        print(f"copied {name} ({size / 1024 / 1024:.1f} MiB)")
    (TARGET / "VERSION").write_text(
        f"pyodide {pinned_version()}\nsha256 pyodide.asm.wasm {digest(TARGET / 'pyodide.asm.wasm')}\n",
        encoding="utf-8",
    )
    print(f"total {total / 1024 / 1024:.1f} MiB -> {TARGET.relative_to(ROOT)}")
    return check()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="verify the vendored runtime only")
    args = parser.parse_args(argv)
    return check() if args.check else copy()


if __name__ == "__main__":
    raise SystemExit(main())

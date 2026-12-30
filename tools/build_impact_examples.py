#!/usr/bin/env python3
"""Bundle the prepared multi-file Impact examples into one JSON document.

``web/examples/<key>/`` holds the source of truth: ``meta.json`` plus ``old/`` and
``new/`` file trees. The page cannot read directories, so it fetches a single
bundle instead. This script writes that bundle; ``tests/test_impact_examples.py``
re-runs it and fails if the committed bundle and the directories disagree.

    python3 tools/build_impact_examples.py
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "web" / "examples"
BUNDLE = EXAMPLES / "index.json"
VERSIONS = ("old", "new")

# The page offers the projects in this order and opens on the first one. It is an
# editorial order, not an alphabetical accident: ``cart_pricing`` goes first
# because it is the demo case — one linked file observed unchanged, and one file
# with no call path that is nevertheless observed to change. A new example that is
# not listed here lands after these, in name order.
PREFERRED_ORDER = ("cart_pricing", "date_formatting", "input_validation")


def _ordered(directories: list[Path]) -> list[Path]:
    rank = {key: index for index, key in enumerate(PREFERRED_ORDER)}
    return sorted(directories, key=lambda path: (rank.get(path.name, len(rank)), path.name))


def _read_tree(directory: Path, files: list[str]) -> dict[str, str]:
    tree = {}
    for name in files:
        path = directory / name
        if not path.is_file():
            raise SystemExit(f"missing {path}")
        tree[name] = path.read_text(encoding="utf-8")
    return tree


def build_bundle() -> dict:
    examples = []
    directories = _ordered([path for path in EXAMPLES.iterdir() if path.is_dir()])
    if not directories or directories[0].name != PREFERRED_ORDER[0]:
        raise SystemExit(f"{PREFERRED_ORDER[0]} must be the first prepared project")
    for directory in directories:
        meta_path = directory / "meta.json"
        if not meta_path.is_file():
            raise SystemExit(f"missing {meta_path}")
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        # Sorted, not narrative order: the page lists checkboxes in this order.
        files = sorted(meta["files"])
        on_disk = {
            path.name
            for version in VERSIONS
            for path in (directory / version).glob("*.py")
        }
        if on_disk != set(files):
            raise SystemExit(
                f"{directory.name}: meta.json lists {sorted(files)} but the trees hold {sorted(on_disk)}"
            )
        examples.append({
            "key": directory.name,
            "label": meta["label"],
            "note": meta["note"],
            "entry": meta["entry"],
            "files": files,
            "inputs": meta["inputs"],
            "claims": meta["claims"],
            "old": _read_tree(directory / "old", files),
            "new": _read_tree(directory / "new", files),
        })
    if not examples:
        raise SystemExit("no examples found")
    return {"examples": examples}


def render_bundle() -> str:
    return json.dumps(build_bundle(), indent=2, ensure_ascii=False, sort_keys=False) + "\n"


def main() -> None:
    text = render_bundle()
    BUNDLE.write_text(text, encoding="utf-8")
    count = len(json.loads(text)["examples"])
    print(f"wrote {BUNDLE.relative_to(ROOT)} ({count} examples, {len(text)} bytes)")


if __name__ == "__main__":
    main()

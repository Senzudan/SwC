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
    for directory in sorted(path for path in EXAMPLES.iterdir() if path.is_dir()):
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

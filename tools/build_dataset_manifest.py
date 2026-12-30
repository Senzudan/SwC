#!/usr/bin/env python3
"""Hash an already-approved local dataset checkout into a compact JSON manifest.

This tool never downloads, copies, executes or publishes dataset content.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

EXCLUDED_PARTS = {".git", ".venv", "venv", "node_modules", "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache"}
REVISION_RE = re.compile(r"^(?:[a-fA-F0-9]{40}|[a-fA-F0-9]{64})$")
DATASET_ID_RE = re.compile(r"^[a-z0-9][a-z0-9._-]*$")


def _https(value: str, field: str) -> str:
    parsed = urlparse(value)
    if parsed.scheme != "https" or not parsed.netloc:
        raise ValueError(f"{field} must be an https URL")
    return value


def _hash(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def iter_files(root: Path):
    files = []
    for path in root.rglob("*"):
        if path.is_symlink():
            continue
        relative = path.relative_to(root)
        if any(part in EXCLUDED_PARTS for part in relative.parts):
            continue
        if path.name == ".DS_Store" or not path.is_file():
            continue
        files.append((relative.as_posix(), path))
    yield from sorted(files, key=lambda item: item[0])


def build_manifest(root: Path, *, dataset_id: str, source_url: str,
                   source_revision: str, rights_review_url: str) -> dict:
    root = root.expanduser().resolve(strict=True)
    if not root.is_dir():
        raise ValueError("root must be a directory")
    if not DATASET_ID_RE.fullmatch(dataset_id):
        raise ValueError("dataset_id must be a lowercase slug")
    source_url = _https(source_url, "source_url")
    rights_review_url = _https(rights_review_url, "rights_review_url")
    if not REVISION_RE.fullmatch(source_revision):
        raise ValueError("source_revision must be a full 40- or 64-character commit SHA")

    records, total_bytes = [], 0
    for relative, path in iter_files(root):
        size = path.stat().st_size
        total_bytes += size
        records.append({"path": relative, "size_bytes": size, "sha256": _hash(path)})
    if not records:
        raise ValueError("dataset directory contains no eligible regular files")

    return {
        "schema_version": "1.0",
        "dataset_id": dataset_id,
        "source_url": source_url,
        "source_revision": source_revision.lower(),
        "rights_review_url": rights_review_url,
        "generated_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "file_count": len(records),
        "total_bytes": total_bytes,
        "files": records,
    }


def write_manifest(root: Path, output: Path, **metadata) -> dict:
    root = root.expanduser().resolve(strict=True)
    output = output.expanduser().resolve()
    if output == root or root in output.parents:
        raise ValueError("manifest output must be outside the source directory")
    manifest = build_manifest(root, **metadata)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--dataset-id", required=True)
    parser.add_argument("--source-url", required=True)
    parser.add_argument("--source-revision", required=True, help="Full immutable 40- or 64-character commit SHA")
    parser.add_argument("--rights-review-url", required=True, help="HTTPS link to recorded licence/reuse review")
    parser.add_argument("--output", type=Path, required=True, help="Manifest output path outside source directory")
    args = parser.parse_args()
    try:
        manifest = write_manifest(args.root, args.output, dataset_id=args.dataset_id,
            source_url=args.source_url, source_revision=args.source_revision,
            rights_review_url=args.rights_review_url)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(f"Manifest written: {args.output} ({manifest['file_count']} files, {manifest['total_bytes']} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

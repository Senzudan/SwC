import hashlib
import json
import sys
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from build_dataset_manifest import build_manifest, write_manifest

SCHEMA = json.loads((ROOT / "schemas" / "dataset-manifest.schema.json").read_text(encoding="utf-8"))
VALIDATOR = Draft202012Validator(SCHEMA, format_checker=FormatChecker())
REVISION = "a" * 40
SOURCE = "https://github.com/example/data"
RIGHTS = "https://github.com/example/data/blob/" + REVISION + "/LICENSE"


def test_manifest_hashes_files_and_ignores_tooling_directories(tmp_path):
    root = tmp_path / "checkout"
    root.mkdir()
    (root / "README.md").write_text("hello\n", encoding="utf-8")
    (root / "case.json").write_text('{"case": 1}\n', encoding="utf-8")
    (root / ".git").mkdir()
    (root / ".git" / "config").write_text("not dataset content", encoding="utf-8")
    (root / ".venv").mkdir()
    (root / ".venv" / "cache").write_text("not dataset content", encoding="utf-8")

    manifest = build_manifest(
        root, dataset_id="example-data", source_url=SOURCE,
        source_revision=REVISION, rights_review_url=RIGHTS,
    )
    assert manifest["file_count"] == 2
    assert [item["path"] for item in manifest["files"]] == ["README.md", "case.json"]
    assert manifest["files"][0]["sha256"] == hashlib.sha256(b"hello\n").hexdigest()
    assert manifest["total_bytes"] == len(b"hello\n") + len(b'{"case": 1}\n')
    assert list(VALIDATOR.iter_errors(manifest)) == []


def test_manifest_hashes_large_files_in_chunks(tmp_path):
    root = tmp_path / "checkout"
    root.mkdir()
    payload = b"x" * (1024 * 1024 + 17)
    (root / "large.bin").write_bytes(payload)
    manifest = build_manifest(
        root, dataset_id="large-data", source_url=SOURCE,
        source_revision=REVISION, rights_review_url=RIGHTS,
    )
    assert manifest["files"][0]["sha256"] == hashlib.sha256(payload).hexdigest()
    assert manifest["total_bytes"] == len(payload)


def test_manifest_requires_full_immutable_revision(tmp_path):
    root = tmp_path / "checkout"
    root.mkdir()
    (root / "one.txt").write_text("1", encoding="utf-8")
    with pytest.raises(ValueError, match="full 40- or 64-character"):
        build_manifest(
            root, dataset_id="example-data", source_url=SOURCE,
            source_revision="main", rights_review_url=RIGHTS,
        )


@pytest.mark.parametrize("url", ["http://example.com/data", "not-a-url"])
def test_manifest_requires_https_source_and_rights_urls(tmp_path, url):
    root = tmp_path / "checkout"
    root.mkdir()
    (root / "one.txt").write_text("1", encoding="utf-8")
    with pytest.raises(ValueError, match="https URL"):
        build_manifest(
            root, dataset_id="example-data", source_url=url,
            source_revision=REVISION, rights_review_url=RIGHTS,
        )


def test_manifest_rejects_empty_directories(tmp_path):
    root = tmp_path / "checkout"
    root.mkdir()
    with pytest.raises(ValueError, match="no eligible regular files"):
        build_manifest(
            root, dataset_id="example-data", source_url=SOURCE,
            source_revision=REVISION, rights_review_url=RIGHTS,
        )


def test_manifest_does_not_follow_symlinks(tmp_path):
    root = tmp_path / "checkout"
    outside = tmp_path / "outside.txt"
    root.mkdir()
    outside.write_text("external", encoding="utf-8")
    (root / "linked.txt").symlink_to(outside)
    with pytest.raises(ValueError, match="no eligible regular files"):
        build_manifest(
            root, dataset_id="example-data", source_url=SOURCE,
            source_revision=REVISION, rights_review_url=RIGHTS,
        )


def test_manifest_output_must_be_outside_source_directory(tmp_path):
    root = tmp_path / "checkout"
    root.mkdir()
    (root / "one.txt").write_text("1", encoding="utf-8")
    with pytest.raises(ValueError, match="outside the source directory"):
        write_manifest(
            root, root / "manifest.json", dataset_id="example-data",
            source_url=SOURCE, source_revision=REVISION, rights_review_url=RIGHTS,
        )

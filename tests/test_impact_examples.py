"""The prepared impact projects, and the bundle the page actually fetches.

``web/examples/<key>/{meta.json,old/,new/}`` is the source of truth; the page
fetches one bundle. These tests keep the bundle generated, keep the trees honest
(old and new may differ only in the files the claims call changed), and keep every
claim pointing at a file that exists.
"""

import ast
import json
import re
from pathlib import Path

import pytest

from build_impact_examples import (
    EXAMPLES,
    PREFERRED_ORDER,
    build_bundle,
    render_bundle,
)

ROOT = Path(__file__).resolve().parents[1]
BUNDLE_PATH = ROOT / "web" / "examples" / "index.json"
BUNDLE = json.loads(BUNDLE_PATH.read_text(encoding="utf-8"))
KEYS = {"cart_pricing", "date_formatting", "input_validation"}


def test_the_committed_bundle_is_what_the_directories_produce():
    assert BUNDLE_PATH.read_text(encoding="utf-8") == render_bundle(), (
        "web/examples/index.json is stale; run python tools/build_impact_examples.py"
    )


def test_the_cart_project_is_the_first_thing_the_impact_view_shows():
    """The page lists the projects in bundle order and opens on the first one."""
    assert [example["key"] for example in BUNDLE["examples"]][0] == "cart_pricing"
    assert PREFERRED_ORDER[0] == "cart_pricing"


def test_every_prepared_project_has_a_deliberate_place_in_the_order():
    """Adding an example means deciding where it goes, not inheriting a sort."""
    assert set(PREFERRED_ORDER) == KEYS


def test_exactly_the_three_named_domains_are_prepared():
    keys = {example["key"] for example in BUNDLE["examples"]}
    assert keys == KEYS
    assert len(BUNDLE["examples"]) == 3


@pytest.mark.parametrize("key", sorted(KEYS))
def test_both_trees_hold_exactly_the_listed_files(key):
    directory = EXAMPLES / key
    meta = json.loads((directory / "meta.json").read_text(encoding="utf-8"))
    listed = set(meta["files"])
    for version in ("old", "new"):
        on_disk = {path.name for path in (directory / version).glob("*.py")}
        assert on_disk == listed, f"{key}/{version}: {sorted(on_disk)} != {sorted(listed)}"
    assert len(listed) >= 4, "an impact example has to span several files"


@pytest.mark.parametrize("key", sorted(KEYS))
def test_only_the_claimed_files_actually_differ(key):
    directory = EXAMPLES / key
    meta = json.loads((directory / "meta.json").read_text(encoding="utf-8"))
    changed = set()
    for name in meta["files"]:
        old = (directory / "old" / name).read_text(encoding="utf-8")
        new = (directory / "new" / name).read_text(encoding="utf-8")
        if old != new:
            changed.add(name)
    assert changed == set(meta["claims"]["static"]["changed"]), (
        f"{key}: the trees differ in {sorted(changed)} but the claims say "
        f"{sorted(meta['claims']['static']['changed'])}"
    )


@pytest.mark.parametrize("key", sorted(KEYS))
def test_every_file_parses_and_the_entry_point_exists_in_both_versions(key):
    directory = EXAMPLES / key
    meta = json.loads((directory / "meta.json").read_text(encoding="utf-8"))
    module, _, function = meta["entry"].partition(".")
    assert module and function, meta["entry"]
    for version in ("old", "new"):
        for name in meta["files"]:
            source = (directory / version / name).read_text(encoding="utf-8")
            ast.parse(source, filename=f"{key}/{version}/{name}")
        entry_source = (directory / version / f"{module}.py").read_text(encoding="utf-8")
        assert re.search(rf"^def {function}\(", entry_source, re.MULTILINE), (
            f"{key}/{version}: {module}.py does not define {function}"
        )


@pytest.mark.parametrize("key", sorted(KEYS))
def test_claims_reference_real_files_and_agree_with_each_other(key):
    directory = EXAMPLES / key
    meta = json.loads((directory / "meta.json").read_text(encoding="utf-8"))
    files = set(meta["files"])
    groups = meta["claims"]["static"]
    assert set(groups) == {"changed", "linked", "unknown", "no_call_path"}
    for group, names in groups.items():
        assert set(names) <= files, f"{key}: {group} names a missing file"
    labelled = [name for names in groups.values() for name in names]
    assert sorted(labelled) == sorted(files), f"{key}: static claims are not a partition"

    observed = meta["claims"]["observed"]
    assert set(observed) == {"changed", "same", "not_exercised"}
    observed_names = [name for names in observed.values() for name in names]
    assert sorted(observed_names) == sorted(files), f"{key}: observed claims are not a partition"

    for name in meta["claims"]["linked_but_unaffected"]:
        assert name in groups["linked"], name
        assert name in observed["same"], name


def test_one_example_carries_the_required_linked_but_unaffected_case():
    carriers = [
        example["key"] for example in BUNDLE["examples"]
        if example["claims"]["linked_but_unaffected"]
    ]
    assert carriers == ["cart_pricing"], (
        "the cart project is the prepared case where a linked file is observed unchanged"
    )
    example = next(item for item in BUNDLE["examples"] if item["key"] == "cart_pricing")
    assert example["claims"]["linked_but_unaffected"] == ["badge.py"]


@pytest.mark.parametrize("key", sorted(KEYS))
def test_inputs_are_json_values_and_survive_the_page_transport(key):
    meta = json.loads((EXAMPLES / key / "meta.json").read_text(encoding="utf-8"))
    assert len(meta["inputs"]) >= 2
    for item in meta["inputs"]:
        assert item["note"], "every prepared input needs a note for the page"
        assert isinstance(item["args"], list)
        assert json.loads(json.dumps(item["args"])) == item["args"]
        assert all(not isinstance(value, float) for value in _walk(item["args"])), (
            f"{key}: float inputs lose their form in the JSON page transport"
        )


def _walk(value):
    if isinstance(value, list):
        for item in value:
            yield from _walk(item)
    elif isinstance(value, dict):
        for item in value.values():
            yield from _walk(item)
    else:
        yield value


def test_every_example_lists_its_files_in_a_stable_order():
    for example in BUNDLE["examples"]:
        # The page renders the checkboxes in list order; a sorted list keeps the
        # screenshot and the tests from moving around.
        assert example["files"] == sorted(example["files"])


def test_the_bundle_is_a_single_document_the_page_can_fetch():
    assert set(BUNDLE) == {"examples"}
    text = BUNDLE_PATH.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    for example in BUNDLE["examples"]:
        assert set(example) == {
            "key", "label", "note", "entry", "files", "inputs", "claims", "old", "new",
        }
        assert example["old"].keys() == example["new"].keys() == set(example["files"])
        assert example["label"] and example["note"]
    assert build_bundle()["examples"][0]["key"] == BUNDLE["examples"][0]["key"]

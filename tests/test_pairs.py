import json
from collections import Counter
from pathlib import Path

from swc import run_function


PAIR_ROOT = Path(__file__).parents[1] / "data" / "pairs"
LABELS = {"no_change", "intended_change", "surprise_change"}
REQUIRED_FILES = {"old.py", "new.py", "inputs.json", "meta.json"}


def test_pair_fixture_inventory_and_metadata():
    cases = sorted(path for path in PAIR_ROOT.iterdir() if path.is_dir())
    assert len(cases) == 30

    counts = Counter()
    for case in cases:
        assert {path.name for path in case.iterdir()} == REQUIRED_FILES
        metadata = json.loads((case / "meta.json").read_text(encoding="utf-8"))
        inputs = json.loads((case / "inputs.json").read_text(encoding="utf-8"))
        assert metadata["source"] == "invented"
        assert metadata["label"] in LABELS
        assert metadata["intent"].strip()
        assert metadata["input"] == inputs
        assert "difference_input" in metadata
        if metadata["label"] == "no_change":
            assert metadata["difference_input"] is None
        else:
            assert metadata["difference_input"] == inputs
        counts[metadata["label"]] += 1

    assert counts == Counter({"no_change": 10, "intended_change": 10, "surprise_change": 10})


def test_every_pair_behavior_is_verified_in_docker_sandbox():
    for case in sorted(path for path in PAIR_ROOT.iterdir() if path.is_dir()):
        metadata = json.loads((case / "meta.json").read_text(encoding="utf-8"))
        inputs = json.loads((case / "inputs.json").read_text(encoding="utf-8"))
        old_source = (case / "old.py").read_text(encoding="utf-8")
        new_source = (case / "new.py").read_text(encoding="utf-8")

        old_result = run_function(
            old_source, inputs["function_name"], inputs["args"]
        )
        new_result = run_function(
            new_source, inputs["function_name"], inputs["args"]
        )

        for side, result in (("old", old_result), ("new", new_result)):
            assert result["status"] in {"value", "exception"}, (case.name, side, result)
        if metadata["label"] == "no_change":
            assert old_result == new_result, (case.name, old_result, new_result)
        else:
            assert old_result != new_result, (case.name, old_result, new_result)

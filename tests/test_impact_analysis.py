"""Impact analysis: labels, the prepared claims, observation, and the surprises.

Every assertion here is about the three prepared projects in ``web/examples``.
The claims in each ``meta.json`` were written before the analyser ran, so these
tests are a contract: if the analyser starts disagreeing with a claim, either the
analyser or the claim has to change, deliberately.
"""

import copy
import json
import sys
from pathlib import Path

import pytest

import swc_project

ROOT = Path(__file__).resolve().parents[1]
BUNDLE = json.loads((ROOT / "web" / "examples" / "index.json").read_text(encoding="utf-8"))
EXAMPLES = {example["key"]: example for example in BUNDLE["examples"]}
KEYS = ["cart_pricing", "date_formatting", "input_validation"]
IGNORED = {"elapsed_ms"}


def run_analysis(key: str, **kwargs) -> dict:
    example = EXAMPLES[key]
    return swc_project.impact(
        example["old"],
        example["new"],
        example["entry"],
        [item["args"] for item in example["inputs"]],
        **kwargs,
    )


@pytest.fixture(scope="module")
def results() -> dict:
    return {key: run_analysis(key) for key in KEYS}


def files_with(result: dict, field: str, label: str) -> set:
    return {entry["name"] for entry in result["files"] if entry[field] == label}


def claim(key: str, group: str) -> dict:
    return EXAMPLES[key]["claims"][group]


def strip_volatile(result: dict) -> dict:
    def walk(value):
        if isinstance(value, dict):
            return {name: walk(item) for name, item in value.items() if name not in IGNORED}
        if isinstance(value, list):
            return [walk(item) for item in value]
        return value

    return walk(result)


# --------------------------------------------------------------------- shape


def test_exactly_three_prepared_projects_are_bundled():
    assert list(EXAMPLES) == KEYS
    for key, example in EXAMPLES.items():
        assert example["entry"].split(".")[0] + ".py" in example["files"], key
        assert len(example["files"]) >= 4, key
        assert len(example["inputs"]) >= 2, key
        assert example["old"].keys() == example["new"].keys() == set(example["files"]), key


@pytest.mark.parametrize("key", KEYS)
def test_result_document_has_the_fields_the_page_reads(key):
    result = run_analysis(key)
    assert result["entry"] == EXAMPLES[key]["entry"]
    assert set(result) >= {
        "entry", "files", "runs", "summary", "limits", "changed_functions", "engine", "elapsed_ms",
    }
    assert result["runs"], "at least one prepared input must have run"
    for entry in result["files"]:
        assert set(entry) >= {
            "name", "static", "observed", "changed_functions", "module_level_changed",
            "paths", "unresolved", "opaque_calls", "notes",
            "inputs_exercised", "inputs_differing", "first_difference",
        }
        assert entry["static"] in swc_project.STATIC_LABELS
        assert entry["observed"] in swc_project.OBSERVED_LABELS
    for run in result["runs"]:
        assert run["old"]["status"] in {"value", "exception", "error"}
        assert run["new"]["status"] in {"value", "exception", "error"}
        assert run["display"].startswith(EXAMPLES[key]["entry"] + "(")


# ------------------------------------------------------------------- claims


@pytest.mark.parametrize("key", KEYS)
@pytest.mark.parametrize("label", ["CHANGED", "LINKED", "UNKNOWN", "NO CALL PATH"])
def test_static_labels_match_the_prepared_claims(results, key, label):
    assert files_with(results[key], "static", label) == set(claim(key, "static")[swc_project.STATIC_SLUGS[label]])


@pytest.mark.parametrize("key", KEYS)
@pytest.mark.parametrize("label", ["CHANGED", "SAME", "NOT EXERCISED"])
def test_observed_labels_match_the_prepared_claims(results, key, label):
    field = {"CHANGED": "changed", "SAME": "same", "NOT EXERCISED": "not_exercised"}[label]
    assert files_with(results[key], "observed", label) == set(claim(key, "observed")[field])


@pytest.mark.parametrize("key", KEYS)
def test_every_static_label_is_accounted_for(results, key):
    entries = results[key]["files"]
    assert len(entries) == len(EXAMPLES[key]["files"])
    assert sum(results[key]["summary"]["static"].values()) == len(entries)
    assert sum(results[key]["summary"]["observed"].values()) == len(entries)


# ------------------------------------------------------ the interesting cases


def test_a_linked_file_can_be_observed_unchanged(results):
    """The required linked-but-observed-unchanged case: badge.py in the cart project."""
    cart = results["cart_pricing"]
    badge = next(entry for entry in cart["files"] if entry["name"] == "badge.py")

    assert badge["static"] == "LINKED"
    assert badge["observed"] == "SAME"
    # It was reached and run — "unaffected" here is a positive observation.
    assert badge["inputs_exercised"] == [1, 2]
    assert badge["inputs_differing"] == []
    assert badge["first_difference"] is None
    assert any("pricing.discount_for" in item["path"] for item in badge["paths"])
    assert "badge.py" in cart["summary"]["linked_but_unaffected"]


def test_static_reachability_and_observation_can_disagree_in_both_directions(results):
    cart = results["cart_pricing"]
    assert "badge.py" in files_with(cart, "static", "LINKED")
    assert "badge.py" in files_with(cart, "observed", "SAME")
    formatting = next(entry for entry in cart["files"] if entry["name"] == "formatting.py")
    assert formatting["static"] == "NO CALL PATH"
    assert formatting["observed"] == "CHANGED"
    assert formatting["inputs_differing"] == [2]
    assert "formatting.py" in cart["summary"]["no_call_path_but_observed_changed"]
    assert formatting["first_difference"] is not None


def test_a_file_can_change_its_recorded_behaviour_by_only_being_entered(results):
    """messages.error_text is only called by the new version on input 1."""
    messages = next(entry for entry in results["input_validation"]["files"]
                    if entry["name"] == "messages.py")
    assert messages["static"] == "NO CALL PATH"
    assert messages["observed"] == "CHANGED"
    assert messages["inputs_exercised"] == [1]
    difference = messages["first_difference"]
    assert difference["old"] == "(no event)"
    assert difference["new"].startswith("error_text(")


def test_dynamic_dispatch_is_unknown_rather_than_no_call_path(results):
    dates = {entry["name"]: entry for entry in results["date_formatting"]["files"]}
    assert dates["render.py"]["static"] == "UNKNOWN"
    reasons = " ".join(item["reason"] for item in dates["render.py"]["unresolved"])
    assert "local variable" in reasons
    assert dates["mailer.py"]["static"] == "UNKNOWN"
    assert any(item["via"] for item in dates["mailer.py"]["unresolved"])

    fields = next(entry for entry in results["input_validation"]["files"]
                  if entry["name"] == "fields.py")
    assert fields["static"] == "UNKNOWN"
    assert any("getattr" in item["expression"] or "getattr" in item["reason"]
               for item in fields["unresolved"])


def test_unknown_files_always_carry_their_reason(results):
    for key in KEYS:
        for entry in results[key]["files"]:
            if entry["static"] == "UNKNOWN":
                assert entry["unresolved"], f"{key}/{entry['name']}: UNKNOWN with no reason"
                for item in entry["unresolved"]:
                    assert item["reason"]
                    assert item["function"]
                    assert item["version"] in {"old", "new"}


def test_linked_files_always_carry_a_call_path(results):
    for key in KEYS:
        for entry in results[key]["files"]:
            if entry["static"] == "LINKED":
                assert entry["paths"], f"{key}/{entry['name']}: LINKED with no path"
                for item in entry["paths"]:
                    assert " -> " in item["path"] or "." in item["path"]


def test_direct_and_indirect_callers_are_both_found(results):
    cart = {entry["name"]: entry for entry in results["cart_pricing"]["files"]}
    assert any(item["path"] == "cart.checkout_total -> pricing.discount_for"
               for item in cart["cart.py"]["paths"])
    assert any(
        item["path"] == "invoice.invoice_total -> cart.checkout_total -> pricing.discount_for"
        for item in cart["invoice.py"]["paths"]
    )
    dates = {entry["name"]: entry for entry in results["date_formatting"]["files"]}
    assert any(
        item["path"] == "calendar_view.month_header -> formatters.short_date -> dates.format_date"
        for item in dates["calendar_view.py"]["paths"]
    )


def test_files_that_were_never_entered_say_so(results):
    dates = {entry["name"]: entry for entry in results["date_formatting"]["files"]}
    assert dates["static_page.py"]["observed"] == "NOT EXERCISED"
    assert dates["static_page.py"]["inputs_exercised"] == []
    assert dates["static_page.py"]["first_difference"] is None
    assert dates["static_page.py"]["static"] == "NO CALL PATH"

    audit = next(entry for entry in results["input_validation"]["files"]
                 if entry["name"] == "audit.py")
    assert audit["observed"] == "NOT EXERCISED"
    assert audit["static"] == "UNKNOWN"


def test_changed_functions_are_named_per_file(results):
    cart = {entry["name"]: entry for entry in results["cart_pricing"]["files"]}
    assert [item["qualname"] for item in cart["pricing.py"]["changed_functions"]] == [
        "pricing.discount_for"
    ]
    assert [item["change"] for item in cart["pricing.py"]["changed_functions"]] == ["modified"]
    assert "pricing.discount_for" in results["cart_pricing"]["changed_functions"]
    for key in KEYS:
        for entry in results[key]["files"]:
            if entry["static"] != "CHANGED":
                assert entry["changed_functions"] == []
                assert entry["module_level_changed"] is False


def test_opaque_calls_are_counted_and_named_in_a_note(results):
    validation = {entry["name"]: entry for entry in results["input_validation"]["files"]}
    # messages.error_text calls TEXTS.get(...): a method on a value the analyser
    # cannot type. It is counted, and it does not turn the file into UNKNOWN.
    assert validation["messages.py"]["opaque_calls"] >= 1
    assert validation["messages.py"]["static"] == "NO CALL PATH"
    assert any("cannot type" in note for note in validation["messages.py"]["notes"])


# ---------------------------------------------------------------- behaviour


@pytest.mark.parametrize("key", KEYS)
def test_analysis_is_deterministic(key):
    assert strip_volatile(run_analysis(key)) == strip_volatile(run_analysis(key))


@pytest.mark.parametrize("key", KEYS)
def test_each_run_leaves_no_trace_of_the_project(key):
    before = set(sys.modules)
    trace_before = sys.gettrace()
    run_analysis(key)
    assert sys.gettrace() is trace_before is None
    stems = {Path(name).stem for name in EXAMPLES[key]["files"]}
    assert not (stems & set(sys.modules)), "project modules leaked into sys.modules"
    assert set(sys.modules) == before, "a run added or removed modules"


@pytest.mark.parametrize("key", KEYS)
def test_inputs_are_not_mutated_by_the_run(key):
    example = EXAMPLES[key]
    inputs = copy.deepcopy([item["args"] for item in example["inputs"]])
    original = copy.deepcopy(inputs)
    swc_project.impact(example["old"], example["new"], example["entry"], inputs)
    assert inputs == original


def test_each_version_gets_its_own_copy_of_the_arguments():
    """A version that mutates its argument must not hand the result to the other."""
    old = {"main.py": "def run(items):\n    items.sort()\n    return len(items)\n"}
    new = {"main.py": "def run(items):\n    items.append(9)\n    return len(items)\n"}
    inputs = [[[3, 1, 2]]]
    result = swc_project.impact(old, new, "main.run", inputs)
    run = result["runs"][0]
    assert run["old"]["value"] == "3", "the old version must start from the whole list"
    assert run["new"]["value"] == "4"
    assert inputs == [[[3, 1, 2]]], "the caller's list must be untouched"
    entry = result["files"][0]
    assert entry["observed"] == "CHANGED"
    assert entry["first_difference"] is not None


def test_a_missing_entry_point_is_refused():
    with pytest.raises(ValueError):
        swc_project.impact({"a.py": "x = 1\n"}, {"a.py": "x = 2\n"}, "nope.run", [])


def test_a_syntax_error_is_refused_with_the_file_name():
    with pytest.raises(ValueError, match="broken.py"):
        swc_project.impact({"broken.py": "def f(:\n"}, {"broken.py": "def f():\n    pass\n"},
                           "broken.f", [])


def test_the_budget_stops_the_run():
    example = EXAMPLES["cart_pricing"]
    with pytest.raises(TimeoutError):
        swc_project.impact(
            example["old"], example["new"], example["entry"],
            [item["args"] for item in example["inputs"]], budget_ms=0,
        )


@pytest.mark.parametrize(
    "request_json, message",
    [
        (json.dumps({"old": {"a.py": "x=1\n"}, "new": {}, "entry": "a.f"}), "same file names"),
        (json.dumps({"old": {"a.py": "x=1\n", "b.py": "y=1\n"},
                     "new": {"a.py": "x=1\n", "b.py": "y=2\n"},
                     "entry": "a.f", "inputs": "no"}), "list of positional"),
        (json.dumps({"old": {}, "new": {}, "entry": "a.f", "inputs": []}), "same file names|entry"),
    ],
)
def test_impact_json_rejects_bad_requests(request_json, message):
    with pytest.raises(ValueError, match=message):
        swc_project.impact_json(request_json)


def test_impact_json_round_trips_a_real_request():
    example = EXAMPLES["date_formatting"]
    request = {
        "old": example["old"],
        "new": example["new"],
        "entry": example["entry"],
        "inputs": [item["args"] for item in example["inputs"]],
    }
    result = json.loads(swc_project.impact_json(json.dumps(request)))
    assert result["entry"] == example["entry"]
    assert len(result["files"]) == len(example["files"])
    assert result["summary"]["observed"]["CHANGED"] >= 1


@pytest.mark.parametrize("key", KEYS)
def test_the_result_states_that_coverage_is_incomplete(key):
    limits = " ".join(run_analysis(key)["limits"]).lower()
    assert "not complete" in limits
    assert "prepared" in limits
    for phrase in ("unresolved", "unknown"):
        assert phrase in limits

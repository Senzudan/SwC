"""Evidence adapter tests."""
import json
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker
import pytest
import swc_project
from swc_evidence import build_evidence_document

ROOT = Path(__file__).resolve().parents[1]
BUNDLE = json.loads((ROOT / "web" / "examples" / "index.json").read_text(encoding="utf-8"))
EXAMPLES = {item["key"]: item for item in BUNDLE["examples"]}
SCHEMA = json.loads((ROOT / "schemas" / "evidence-record.schema.json").read_text(encoding="utf-8"))
VALIDATOR = Draft202012Validator(SCHEMA, format_checker=FormatChecker())


def report_for(key):
    item = EXAMPLES[key]
    return swc_project.impact(item["old"], item["new"], item["entry"], [row["args"] for row in item["inputs"]])


def context_for(key, status="completed", omit_run_id=False, run_id=None):
    execution = {
        "status": status, "run_id": run_id or ("test-run-" + key), "runtime": "test-runtime",
        "runtime_version": "3.12-test", "completed_at": "2026-12-30T08:59:30Z",
        "input_digest": "test-inputs-" + key,
    }
    if omit_run_id:
        execution.pop("run_id")
    return {
        "provenance": {"source_type": "prepared_example", "case_id": key,
                       "base_commit": "test-base", "head_commit": "test-head"},
        "analysis": {"tool": "SwC adapter tests", "tool_version": "test",
                     "created_at": "2026-12-30T09:00:00Z"},
        "execution": execution,
    }


def find(document, path, kind, method=None):
    matches = [r for r in document["records"]
               if r["subject"]["path"] == path and r["claim_type"] == kind
               and (method is None or r["analysis"]["method"] == method)]
    assert len(matches) == 1, (path, kind, method, matches)
    return matches[0]


@pytest.mark.parametrize("key", ["cart_pricing", "date_formatting", "input_validation"])
def test_all_records_validate(key):
    document = build_evidence_document(report_for(key), context_for(key))
    errors = [error.message for row in document["records"] for error in VALIDATOR.iter_errors(row)]
    assert errors == []


def test_linked_same_and_no_path_changed_are_distinct():
    document = build_evidence_document(report_for("cart_pricing"), context_for("cart_pricing"))
    assert find(document, "badge.py", "LINKED", "static_ast")["evidence"][0]["kind"] == "resolved_call"
    badge = find(document, "badge.py", "OBSERVED", "runtime_trace")
    assert badge["summary"].startswith("Runtime traces matched")
    assert "finite input set" in " ".join(badge["limitations"])
    static = find(document, "formatting.py", "UNKNOWN", "static_ast")
    observed = find(document, "formatting.py", "OBSERVED", "runtime_trace")
    assert static["evidence"][0]["kind"] == "no_resolved_path"
    assert "not evidence that the file is unaffected" in static["unknown_reason"]
    assert observed["summary"].startswith("Runtime traces differed")


def test_not_exercised_and_dynamic_unknown_remain_unknown():
    document = build_evidence_document(report_for("date_formatting"), context_for("date_formatting"))
    assert "incomplete" in find(document, "render.py", "UNKNOWN", "static_ast")["unknown_reason"].lower()
    calendar = find(document, "calendar_view.py", "UNKNOWN", "runtime_trace")
    assert calendar["execution"]["status"] == "not_exercised"
    assert calendar["execution"]["input_count"] == 0
    assert calendar["evidence"][0]["kind"] == "not_exercised"
    assert "not the same as SAME" in calendar["unknown_reason"]


def test_input_validation_no_path_can_still_be_observed_changed():
    document = build_evidence_document(report_for("input_validation"), context_for("input_validation"))
    assert find(document, "messages.py", "UNKNOWN", "static_ast")["evidence"][0]["kind"] == "no_resolved_path"
    assert find(document, "messages.py", "OBSERVED", "runtime_trace")["summary"].startswith("Runtime traces differed")


def test_direct_changes_are_separate_source_anchors():
    document = build_evidence_document(report_for("cart_pricing"), context_for("cart_pricing"))
    anchors = {row["path"]: row for row in document["change_anchors"]}
    assert set(anchors) == {"pricing.py"}
    assert "not a runtime behavior claim" in anchors["pricing.py"]["summary"]
    assert not any(r["subject"]["path"] == "pricing.py" and r["claim_type"] == "LINKED"
                   for r in document["records"])


@pytest.mark.parametrize("status", ["failed", "not_tested", "not_run"])
def test_failed_or_incomplete_execution_never_emits_observed(status):
    document = build_evidence_document(report_for("cart_pricing"), context_for("cart_pricing", status=status))
    assert not any(r["claim_type"] == "OBSERVED" for r in document["records"])
    assert "No OBSERVED claim is emitted" in find(document, "badge.py", "UNKNOWN", "runtime_trace")["unknown_reason"]


def test_missing_run_id_never_emits_observed():
    document = build_evidence_document(report_for("cart_pricing"), context_for("cart_pricing", omit_run_id=True))
    assert not any(r["claim_type"] == "OBSERVED" for r in document["records"])
    assert "run ID" in find(document, "badge.py", "UNKNOWN", "runtime_trace")["unknown_reason"]


def test_missing_execution_never_emits_observed():
    context = {"provenance": {"source_type": "prepared_example", "case_id": "cart_pricing"},
               "analysis": {"tool": "SwC", "tool_version": "test", "created_at": "2026-12-30T09:00:00Z"}}
    document = build_evidence_document(report_for("cart_pricing"), context)
    assert not any(r["claim_type"] == "OBSERVED" for r in document["records"])


def test_explicit_prediction_is_guessed_only_before_reveal():
    prediction = [{"path": "badge.py", "actor": "human", "label": "NOT_AFFECTED",
                   "predicted_at": "2026-12-30T08:58:00Z"}]
    document = build_evidence_document(report_for("cart_pricing"), context_for("cart_pricing"), prediction)
    guessed = find(document, "badge.py", "GUESSED", "human_prediction")
    assert guessed["prediction"]["label"] == "NOT_AFFECTED"
    assert VALIDATOR.is_valid(guessed)
    late = [{**prediction[0], "predicted_at": "2026-12-30T09:00:00Z"}]
    with pytest.raises(ValueError, match="before results were revealed"):
        build_evidence_document(report_for("cart_pricing"), context_for("cart_pricing"), late)


def test_model_prediction_requires_model_id():
    prediction = [{"path": "badge.py", "actor": "model", "label": "AFFECTED",
                   "predicted_at": "2026-12-30T08:58:00Z"}]
    with pytest.raises(ValueError, match="model_id"):
        build_evidence_document(report_for("cart_pricing"), context_for("cart_pricing"), prediction)


def test_ids_are_deterministic_and_report_is_not_mutated():
    report = report_for("cart_pricing")
    original = json.loads(json.dumps(report))
    context = context_for("cart_pricing")
    first = build_evidence_document(report, context)
    assert first == build_evidence_document(report, context)
    assert report == original
    ids = [row["claim_id"] for row in first["records"]]
    assert len(ids) == len(set(ids))


def test_missing_provenance_is_rejected():
    context = {"provenance": {"source_type": "prepared_example"},
               "analysis": {"tool": "SwC", "tool_version": "test", "created_at": "2026-12-30T09:00:00Z"}}
    with pytest.raises(ValueError, match="provenance.case_id"):
        build_evidence_document(report_for("cart_pricing"), context)


def test_duplicate_paths_and_bad_labels_are_rejected():
    report = report_for("cart_pricing")
    report["files"].append(dict(report["files"][0]))
    with pytest.raises(ValueError, match="duplicate path"):
        build_evidence_document(report, context_for("cart_pricing"))
    report = report_for("cart_pricing")
    report["files"][0]["static"] = "SAFE"
    with pytest.raises(ValueError, match="unsupported static label"):
        build_evidence_document(report, context_for("cart_pricing"))



def test_runtime_claim_ids_are_scoped_to_the_explicit_run_id():
    report = report_for("cart_pricing")
    first = build_evidence_document(report, context_for("cart_pricing"))
    second = build_evidence_document(report, context_for("cart_pricing", run_id="a-distinct-test-run"))
    first_record = find(first, "badge.py", "OBSERVED", "runtime_trace")
    second_record = find(second, "badge.py", "OBSERVED", "runtime_trace")
    assert first_record["claim_id"] != second_record["claim_id"]

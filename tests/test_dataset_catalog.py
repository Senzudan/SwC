import json
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parents[1]
CATALOG = json.loads((ROOT / "data" / "case-sources.json").read_text(encoding="utf-8"))
SCHEMA = json.loads((ROOT / "schemas" / "dataset-source.schema.json").read_text(encoding="utf-8"))
VALIDATOR = Draft202012Validator(SCHEMA, format_checker=FormatChecker())


def test_every_source_matches_schema():
    errors = [f"{row['id']}: {e.message}" for row in CATALOG["sources"] for e in VALIDATOR.iter_errors(row)]
    assert errors == []


def test_only_first_party_prepared_projects_are_imported():
    imported = [row["id"] for row in CATALOG["sources"] if row["status"] == "available" or row["execution"]["imported_into_swc"]]
    assert imported == ["swc-prepared-projects"]


def test_unknown_licence_and_snippet_sources_stay_out_of_project_corpus():
    sources = {row["id"]: row for row in CATALOG["sources"]}
    assert sources["pybughive"]["rights"]["dataset_repository_license_status"] == "not_declared"
    assert sources["bugsinpy"]["status"] == "blocked_license_review"
    assert sources["pyresbugs"]["granularity"] == "residual_buggy_fixed_snippet_pair"
    assert sources["pytracebugs"]["granularity"] == "buggy_stable_function_snippet"


def test_source_registry_does_not_claim_external_case_imports():
    assert all(
        not source["execution"]["imported_into_swc"]
        for source in CATALOG["sources"]
        if source["id"] != "swc-prepared-projects"
    )

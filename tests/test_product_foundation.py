import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_product_foundation_pages_and_navigation_exist():
    for name in ("home.html", "index.html", "workspace.html", "library.html", "help.html", "site.css", "site-nav.css"):
        assert (ROOT / "web" / name).is_file(), name

    home = (ROOT / "web" / "home.html").read_text(encoding="utf-8")
    landing = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
    library = (ROOT / "web" / "library.html").read_text(encoding="utf-8")
    help_page = (ROOT / "web" / "help.html").read_text(encoding="utf-8")
    workspace = (ROOT / "web" / "workspace.html").read_text(encoding="utf-8")

    assert "Understand what a Python code change affects." in landing
    assert 'href="/workspace.html"' in landing
    assert "You can start without knowing Python." in landing
    assert "It is an edit to a program" in help_page
    assert "See What Changes · by Senzudan" in landing
    assert "See What Changes · by Senzudan" in workspace
    assert "See What Changes · by Senzudan" in landing
    assert "See What Changes · by Senzudan" in library
    assert "See What Changes · by Senzudan" in help_page
    assert 'href="/workspace.html">Open SwC workspace' in landing
    assert 'href="/library.html"' in landing
    assert 'href="/help.html"' in landing
    assert "workspace.html?project=cart_pricing#view-impact" in library
    assert "workspace.html?project=date_formatting#view-impact" in library
    assert "workspace.html?project=input_validation#view-impact" in library
    assert "Static view" in workspace
    assert "Run results" in workspace
    assert "A connection is not proof of a behaviour change" in workspace
    assert "Paste the complete function definition in both boxes" in workspace
    assert "pytest.mark.parametrize" in help_page
    assert "NOT TESTED" in help_page
    assert "branching code path" in (ROOT / "web" / "assets" / "swc-mark.svg").read_text(encoding="utf-8")
    assert "data-platform-roadmap.md" in help_page


def test_case_source_registry_distinguishes_candidate_from_available():
    registry = json.loads((ROOT / "data" / "case-sources.json").read_text(encoding="utf-8"))
    sources = {item["id"]: item for item in registry["sources"]}

    assert sources["swc-prepared-projects"]["status"] == "available"
    assert sources["swe-bench"]["status"] == "candidate_not_imported"
    assert sources["swe-bench"]["execution"]["requires_docker"] is True
    assert sources["bugsinpy"]["status"] == "blocked_license_review"
    assert sources["bugsinpy"]["rights"]["dataset_repository_license"] == "unknown"
    assert sources["pybughive"]["status"] == "candidate_not_imported"
    assert sources["pyresbugs"]["granularity"] == "residual_buggy_fixed_snippet_pair"
    assert sources["pytracebugs"]["granularity"] == "buggy_stable_function_snippet"
    assert sum(source["execution"]["imported_into_swc"] for source in registry["sources"]) == 1


def test_evidence_schema_preserves_four_distinct_claim_types():
    schema = json.loads((ROOT / "schemas" / "evidence-record.schema.json").read_text(encoding="utf-8"))

    assert schema["properties"]["claim_type"]["enum"] == ["OBSERVED", "LINKED", "GUESSED", "UNKNOWN"]
    assert len(schema["allOf"]) == 4
    assert all("if" in item and "then" in item for item in schema["allOf"])
    assert "prediction" in schema["properties"]
    assert "unknown_reason" in schema["properties"]


def test_cloudflare_pages_uses_supported_project_python_version():
    python_version = (ROOT / ".python-version").read_text(encoding="utf-8").strip()
    project_metadata = (ROOT / "pyproject.toml").read_text(encoding="utf-8")

    assert python_version == "3.12"
    assert 'requires-python = ">=3.12,<3.13"' in project_metadata

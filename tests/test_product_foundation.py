import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_product_foundation_pages_and_navigation_exist():
    for name in ("home.html", "library.html", "help.html", "site.css", "site-nav.css"):
        assert (ROOT / "web" / name).is_file(), name

    home = (ROOT / "web" / "home.html").read_text(encoding="utf-8")
    library = (ROOT / "web" / "library.html").read_text(encoding="utf-8")
    help_page = (ROOT / "web" / "help.html").read_text(encoding="utf-8")
    workspace = (ROOT / "web" / "index.html").read_text(encoding="utf-8")

    assert 'href="/library.html"' in home
    assert 'href="/help.html"' in home
    assert 'href="/home.html"' in workspace
    assert "cart_pricing" in library
    assert "SWE-bench" in library and "NOT IMPORTED" in library
    assert "LICENCE REVIEW REQUIRED" in library
    assert "pytest.mark.parametrize" in help_page
    assert "NOT TESTED" in help_page


def test_case_source_registry_distinguishes_candidate_from_available():
    registry = json.loads((ROOT / "data" / "case-sources.json").read_text(encoding="utf-8"))
    sources = {item["id"]: item for item in registry["sources"]}

    assert sources["swc-prepared-projects"]["status"] == "available"
    assert sources["swe-bench"]["status"] == "candidate_not_imported"
    assert sources["swe-bench"]["execution"]["requires_docker"] is True
    assert sources["bugsinpy"]["status"] == "blocked_license_review"
    assert sources["bugsinpy"]["repository_license"] == "unknown"


def test_evidence_schema_preserves_four_distinct_claim_types():
    schema = json.loads((ROOT / "schemas" / "evidence-record.schema.json").read_text(encoding="utf-8"))

    assert schema["properties"]["claim_type"]["enum"] == ["OBSERVED", "LINKED", "GUESSED", "UNKNOWN"]
    assert len(schema["allOf"]) == 4
    assert all("if" in item and "then" in item for item in schema["allOf"])
    assert "prediction" in schema["properties"]
    assert "unknown_reason" in schema["properties"]

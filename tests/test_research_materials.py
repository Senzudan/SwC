from pathlib import Path
import csv

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"


def test_learner_study_pack_has_protocol_consent_tasks_rubric_and_data_template():
    plan = (DOCS / "learner-study-plan.md").read_text(encoding="utf-8")
    guide = (DOCS / "learner-study-facilitator-guide.md").read_text(encoding="utf-8")
    rubric = (DOCS / "learner-study-rubric.md").read_text(encoding="utf-8")

    assert "adults aged 18 or older only" in plan
    assert "responsible adult supervisor" in plan
    assert "no participant sessions have been run" in plan
    assert "cart_pricing" in plan and "date_formatting" in plan
    assert "consent" in guide.lower()
    assert "Do you understand the information and agree to take part?" in guide
    assert "Do not include" in guide
    assert "LINKED but observed SAME" in rubric
    assert "NO CALL PATH but observed CHANGED" in rubric
    assert "NOT EXERCISED" in rubric
    assert "NOT TESTED vs NO DIFFERENCE FOUND" in rubric


def test_learner_data_template_contains_no_direct_identifier_columns_and_is_empty():
    path = DOCS / "learner-study-data-template.csv"
    with path.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.reader(handle))
    assert len(rows) == 1
    headers = set(rows[0])
    assert "participant_code" in headers
    forbidden = {"name", "email", "phone", "date_of_birth", "school", "employer", "ip_address"}
    assert not (headers & forbidden)

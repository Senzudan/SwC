"""``swc diff`` on a real git history.

The pair mode shows the demo; git mode has to survive an actual working tree:
one commit that edits a function, one that only reformats, one that deletes a
module. The labels have to follow the code, not the diff noise.
"""

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "tools" / "swc_diff.py"

BASE = {
    "pricing.py": 'def rate():\n    return 0.10\n\n\ndef discount_for(total):\n    return round(total * rate(), 2)\n',
    "cart.py": 'import pricing\n\n\ndef checkout_total(items):\n    subtotal = sum(items)\n    return subtotal - pricing.discount_for(subtotal)\n',
    "noise.py": 'def label(value):\n    return "x" * value\n',
}


def git(repo: Path, *args: str) -> str:
    completed = subprocess.run(
        ["git", "-C", str(repo), *args], text=True, capture_output=True, check=False,
    )
    assert completed.returncode == 0, completed.stderr
    return completed.stdout


def commit(repo: Path, message: str) -> None:
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", message)


@pytest.fixture()
def repo(tmp_path) -> Path:
    root = tmp_path / "repo"
    (root / "app").mkdir(parents=True)
    git(root, "init", "-q", ".")
    git(root, "config", "user.email", "t@example.com")
    git(root, "config", "user.name", "t")
    for name, source in BASE.items():
        (root / "app" / name).write_text(source, encoding="utf-8")
    commit(root, "base")

    # A real change: one constant inside the callee.
    (root / "app" / "pricing.py").write_text(
        BASE["pricing.py"].replace("0.10", "0.12"), encoding="utf-8"
    )
    commit(root, "raise the rate")

    # Diff noise: whitespace and a comment, no behaviour.
    (root / "app" / "noise.py").write_text(
        'def label(value):\n\n    # still the same\n    return "x"  *  value\n', encoding="utf-8"
    )
    commit(root, "reformat")
    return root


def run(repo: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(CLI), "--repo", str(repo), *args],
        cwd=str(ROOT), text=True, capture_output=True, check=False, timeout=300,
    )


def test_a_changed_constant_is_a_changed_function(repo):
    completed = run(repo, "--base", "HEAD~2", "--head", "HEAD~1", "--dir", "app",
                    "--sandbox", "host")
    assert completed.returncode == 0, completed.stderr
    report = completed.stdout
    assert "STATIC      CHANGED — pricing.rate (modified)" in report
    assert "IMPORTED-BY cart.py (direct)" in report
    assert "STATIC      LINKED — call path: cart.checkout_total -> pricing.discount_for" in report
    # Nothing was run, so nothing is claimed to have changed.
    assert "OBSERVED    NOT TESTED" in report
    assert "Runs:   none" in report
    assert "Observed    NOT TESTED 3" in report


def test_a_whitespace_only_commit_is_not_a_change(repo):
    completed = run(repo, "--base", "HEAD~1", "--head", "HEAD", "--dir", "app")
    assert completed.returncode == 0, completed.stderr
    assert "no function changed between the two revisions" in completed.stdout
    assert "STATIC      NO CALL PATH" in completed.stdout


def test_prepared_runs_turn_leads_into_evidence(repo, tmp_path):
    spec = tmp_path / "runs.json"
    spec.write_text(json.dumps({"runs": [
        {"entry": "cart.checkout_total", "inputs": [[[200]]], "note": "one cart"},
        {"entry": "noise.label", "inputs": [[3]], "note": "untouched module"},
    ]}), encoding="utf-8")
    completed = run(repo, "--base", "HEAD~2", "--head", "HEAD~1", "--dir", "app",
                    "--spec", str(spec), "--sandbox", "host")
    assert completed.returncode == 0, completed.stderr
    report = completed.stdout
    assert "input: cart.checkout_total([200])" in report
    assert "old:   returned 180.0" in report
    assert "new:   returned 176.0" in report
    # Unchanged module, exercised: SAME is evidence too.
    # Both modules on the call path are exercised, so both are evidence.
    assert "Observed    DIFFERENT 2  SAME 1" in report
    failing = run(repo, "--base", "HEAD~2", "--head", "HEAD~1", "--dir", "app",
                  "--spec", str(spec), "--sandbox", "host", "--fail-on-observed")
    assert failing.returncode == 1


def test_a_run_that_cannot_be_exercised_is_said_out_loud(repo, tmp_path):
    """Wrong arguments are a mistake in the spec, not a SAME verdict."""
    spec = tmp_path / "broken.json"
    spec.write_text(json.dumps({"runs": [
        {"entry": "cart.checkout_total", "inputs": [[[200], [80]]]},
    ]}), encoding="utf-8")
    completed = run(repo, "--base", "HEAD~2", "--head", "HEAD~1", "--dir", "app",
                    "--spec", str(spec), "--sandbox", "host")
    assert completed.returncode == 0, completed.stderr
    report = completed.stdout
    assert "Raised: cart.checkout_total([200], [80]) raised TypeError on both revisions" in report
    assert "not evidence either way" in report
    assert "OBSERVED    SAME" not in report


def test_the_deleted_module_is_reported_and_its_users_are_unknown(repo):
    (repo / "app" / "pricing.py").unlink()
    commit(repo, "drop pricing")
    completed = run(repo, "--base", "HEAD~1", "--head", "HEAD", "--dir", "app")
    assert completed.returncode == 0, completed.stderr
    report = completed.stdout
    assert "pricing.py" in report
    assert "STATIC      CHANGED — deleted in the new revision" in report
    assert "does not exist in the new revision" in report
    assert "STATIC      UNKNOWN — imports pricing.py" in report
    # Being unable to load the module is not the same as being unaffected.
    assert "STATIC      LINKED" not in report
    assert "cart.py\n  STATIC      NO CALL PATH" not in report
    assert "cart.py\n  STATIC      UNKNOWN" in report


def test_a_missing_directory_is_refused(repo):
    completed = run(repo, "--base", "HEAD~1", "--head", "HEAD", "--dir", "not-there")
    assert completed.returncode != 0
    assert "not-there" in (completed.stdout + completed.stderr)


def test_paths_and_notes_come_from_the_revisions_not_the_checkout(repo):
    """Nothing from the working tree leaks in: both sides come from ``git show``."""
    (repo / "app" / "cart.py").write_text("# uncommitted junk\n", encoding="utf-8")
    completed = run(repo, "--base", "HEAD~2", "--head", "HEAD~1", "--dir", "app")
    assert completed.returncode == 0, completed.stderr
    assert "uncommitted junk" not in completed.stdout
    assert "IMPORTED-BY" in completed.stdout

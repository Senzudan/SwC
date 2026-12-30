"""The report ``tools/swc_diff.py`` prints, and the JSON document behind it.

The demo turns on one distinction: a linked caller whose behaviour changes, and a
linked caller whose behaviour does not. Both come from real runs, so both have to
be in the printed report and in the machine-readable document.
"""

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "tools" / "swc_diff.py"
CART = ROOT / "web" / "examples" / "cart_pricing"
NODE = shutil.which("node")
VENDOR = ROOT / "web" / "vendor" / "pyodide" / "pyodide.js"


def run_cli(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(CLI), *args],
        cwd=str(ROOT), text=True, capture_output=True, check=False, timeout=300,
    )


def block(report: str, name: str) -> str:
    """The lines belonging to one file in the printed report."""
    start = report.index(f"\n{name}\n")
    rest = report[start + len(name) + 2:]
    end = rest.find("\n\n")
    return rest[: end if end >= 0 else len(rest)]


@pytest.fixture(scope="module")
def cart_report() -> str:
    completed = run_cli("--pair", str(CART), "--sandbox", "host")
    assert completed.returncode == 0, completed.stderr
    return completed.stdout


def test_the_prepared_cart_project_reports_both_sides_of_the_distinction(cart_report):
    linked_and_changed = block(cart_report, "cart.py")
    assert "STATIC      LINKED" in linked_and_changed
    assert "OBSERVED    DIFFERENT" in linked_and_changed
    assert "old:   returned '$180.00 (discount)'" in linked_and_changed
    assert "new:   returned '$176.00 (discount)'" in linked_and_changed

    linked_and_unchanged = block(cart_report, "badge.py")
    assert "STATIC      LINKED" in linked_and_unchanged
    assert "OBSERVED    SAME" in linked_and_unchanged
    assert "dependency is not impact" in linked_and_unchanged
    # No reproduction is printed for a file that did not change.
    assert "old:" not in linked_and_unchanged


def test_a_file_with_no_call_path_can_still_be_observed_to_change(cart_report):
    formatting = block(cart_report, "formatting.py")
    assert "STATIC      NO CALL PATH" in formatting
    assert "OBSERVED    DIFFERENT" in formatting
    assert "its arguments moved" in formatting
    assert "IMPORTED-BY invoice.py (direct)" in formatting


def test_imports_and_calls_are_reported_separately(cart_report):
    invoice = block(cart_report, "invoice.py")
    assert "IMPORTS     badge.py, cart.py, formatting.py" in invoice
    assert "CALLS       " in invoice
    # The changed file names its importers, direct and indirect.
    pricing = block(cart_report, "pricing.py")
    assert "IMPORTED-BY badge.py (direct); cart.py (direct); invoice.py (indirect via" in pricing
    assert "STATIC      CHANGED — pricing.discount_for (modified)" in pricing


def test_the_report_never_claims_more_than_it_ran(cart_report):
    assert "Observed is evidence. IMPORTS and CALLS are leads. NOT TESTED is neither." in cart_report
    assert "Not complete impact coverage: prepared runs and resolved call sites only." in cart_report
    assert "proves" not in cart_report.lower()
    # Every OBSERVED DIFFERENT line is backed by a concrete old/new pair.
    assert cart_report.count("OBSERVED    DIFFERENT") == 4
    assert cart_report.count("      input: ") == 4


def test_the_json_document_matches_the_report(tmp_path, cart_report):
    out = tmp_path / "report.json"
    completed = run_cli("--pair", str(CART), "--sandbox", "host", "--json", str(out))
    assert completed.returncode == 0, completed.stderr
    document = json.loads(out.read_text(encoding="utf-8"))
    files = {entry["path"]: entry for entry in document["files"]}
    assert set(files) == {"badge.py", "cart.py", "formatting.py", "invoice.py", "pricing.py"}
    assert files["badge.py"]["observed"] == "SAME"
    assert files["badge.py"]["observed_raw"] == "SAME"
    assert files["badge.py"]["static"] == "LINKED"
    assert files["cart.py"]["observed"] == "DIFFERENT"
    assert files["formatting.py"]["static"] == "NO CALL PATH"
    assert files["formatting.py"]["observed"] == "DIFFERENT"
    assert files["pricing.py"]["static"] == "CHANGED"
    for entry in document["files"]:
        if entry["observed"] == "DIFFERENT":
            assert entry["evidence"]["old"] and entry["evidence"]["new"]
    assert document["vocabulary"] == [
        "Observed is evidence. IMPORTS and CALLS are leads. NOT TESTED is neither.",
        "Not complete impact coverage: prepared runs and resolved call sites only.",
    ]
    assert document["runtime"]["sandbox"] == "host"


def test_fail_on_observed_sets_the_exit_code(cart_report):
    failed = run_cli("--pair", str(CART), "--sandbox", "host", "--fail-on-observed")
    assert failed.returncode == 1
    # Same report, just a different exit status.
    assert failed.stdout == cart_report


def test_a_project_without_changes_is_reported_honestly(tmp_path):
    import json as json_module

    pair = tmp_path / "same"
    (pair / "old").mkdir(parents=True)
    (pair / "new").mkdir()
    source = "def f():\n    return 1\n"
    (pair / "old" / "m.py").write_text(source, encoding="utf-8")
    (pair / "new" / "m.py").write_text(source, encoding="utf-8")
    (pair / "meta.json").write_text(json_module.dumps({
        "label": "same",
        "note": "no change at all",
        "entry": "m.f",
        "files": ["m.py"],
        "inputs": [{"args": [], "note": "no arguments"}],
    }), encoding="utf-8")
    completed = run_cli("--pair", str(pair), "--sandbox", "host")
    assert completed.returncode == 0, completed.stderr
    assert "STATIC      NO CALL PATH" in completed.stdout
    assert "OBSERVED    SAME" in completed.stdout
    assert "DIFFERENT" not in completed.stdout


def test_bad_arguments_are_refused_with_a_message():
    both = run_cli("--pair", str(CART), "--repo", ".", "--base", "HEAD", "--head", "HEAD",
                   "--dir", "app")
    assert both.returncode != 0
    assert "not both" in (both.stdout + both.stderr)
    neither = run_cli()
    assert neither.returncode != 0
    assert "git mode needs" in (neither.stdout + neither.stderr)


@pytest.mark.skipif(NODE is None, reason="node is not installed")
@pytest.mark.skipif(not VENDOR.is_file(), reason="run npm install && npm run vendor first")
def test_the_pyodide_sandbox_reports_the_same_verdicts():
    """The demo path executes both revisions in Pyodide; labels must not move."""
    host = run_cli("--pair", str(CART), "--sandbox", "host")
    sandboxed = run_cli("--pair", str(CART), "--sandbox", "pyodide")
    assert sandboxed.returncode == 0, sandboxed.stderr
    assert "Sandbox     pyodide" in sandboxed.stdout

    def labels(report: str) -> dict:
        found = {}
        for line in report.splitlines():
            if line and not line.startswith((" ", "Change:", "Note:", "Runs:", "Summary",
                                             "Observed", "Sandbox", "Observed is evidence",
                                             "Not complete impact")):
                current = line
            elif line.startswith(("  STATIC", "  OBSERVED")):
                key, _, value = line.strip().partition("      ")
                found.setdefault(current, {})[key] = value
        return found

    assert labels(sandboxed.stdout) == labels(host.stdout)
    assert "pyodide 3.12" in sandboxed.stdout

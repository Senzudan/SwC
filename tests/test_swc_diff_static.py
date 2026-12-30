"""The static half of ``tools/swc_diff.py``: imports, importers, changed functions.

An import is not a call, and a whitespace edit is not a change. These tests pin
both down, plus the rule that a module which no longer exists makes its importers
UNKNOWN rather than NO CALL PATH.

Everything here uses ``web/py/swc_project.py`` — the CLI has no second parser.
"""

import ast
import json
import subprocess
from pathlib import Path

import swc_diff
import swc_project

ROOT = Path(__file__).resolve().parents[1]
BUNDLE = json.loads((ROOT / "web" / "examples" / "index.json").read_text(encoding="utf-8"))
CART = {example["key"]: example for example in BUNDLE["examples"]}["cart_pricing"]


def test_import_edges_come_from_the_same_parser_as_the_labels():
    edges = swc_project.import_edges(CART["new"])
    assert edges["cart.py"] == ["pricing.py"]
    assert edges["badge.py"] == ["pricing.py"]
    assert edges["invoice.py"] == ["badge.py", "cart.py", "formatting.py"]
    assert edges["formatting.py"] == []
    # No labels are recomputed here: the call graph and the import map agree on
    # what is project-internal, which is why the CLI can borrow this parser.
    analysis = swc_project.analyse(CART["old"], CART["new"])
    assert set(edges) == set(CART["files"])
    assert set(analysis["files"]) == {Path(name).stem for name in CART["files"]}


def test_importers_are_direct_and_indirect():
    edges = swc_project.import_edges(CART["new"])
    importers = swc_diff.invert_imports(edges)
    assert importers["pricing.py"] == ["badge.py", "cart.py"]
    indirect = dict(swc_diff.indirect_importers("pricing.py", importers))
    assert "invoice.py" in indirect
    assert indirect["invoice.py"][0] == "invoice.py"
    assert indirect["invoice.py"][-1] == "pricing.py"
    # The module itself is never its own importer, at any depth.
    assert "pricing.py" not in indirect


def test_a_whitespace_or_comment_edit_is_not_a_function_change():
    old = "def f(value):\n    return value + 1\n"
    new = "def f(value):\n\n    # a comment that changes nothing\n    return value   +   1\n"
    assert ast.unparse(ast.parse(old)) == ast.unparse(ast.parse(new))
    result = swc_project.analyse({"m.py": old}, {"m.py": new})
    assert result["changed_functions"] == []
    assert result["files"]["m"]["static"] == "NO CALL PATH"


def test_a_real_edit_is_a_function_change():
    old = {"m.py": "def f(value):\n    return value + 1\n"}
    new = {"m.py": "def f(value):\n    return value + 2\n"}
    result = swc_project.analyse(old, new)
    assert result["changed_functions"] == ["m.f"]
    entry = result["files"]["m"]
    assert entry["static"] == "CHANGED"
    assert [item["qualname"] for item in entry["changed_functions_detail"]] == ["m.f"]


def test_an_import_without_a_call_is_still_only_an_import():
    """The import map says "may reach", the call graph says "does reach"."""
    old = {"a.py": "def f():\n    return 1\n", "b.py": "import a\n\n\ndef g():\n    return 2\n"}
    new = {"a.py": "def f():\n    return 2\n", "b.py": "import a\n\n\ndef g():\n    return 2\n"}
    edges = swc_project.import_edges(new)
    assert edges["b.py"] == ["a.py"]
    analysis = swc_project.analyse(old, new)
    # b imports the changed module but never calls into it.
    assert analysis["files"]["b"]["static"] == "NO CALL PATH"
    assert analysis["files"]["b"]["paths"] == []


def test_the_cli_reports_a_deleted_module_as_unknown_for_its_importers(tmp_path):
    repo = tmp_path / "repo"
    (repo / "app").mkdir(parents=True)
    _git(repo, "init", "-q", ".")
    _git(repo, "config", "user.email", "t@example.com")
    _git(repo, "config", "user.name", "t")
    (repo / "app" / "helper.py").write_text("def aid():\n    return 1\n", encoding="utf-8")
    (repo / "app" / "user.py").write_text(
        "from helper import aid\n\n\ndef run():\n    return aid()\n", encoding="utf-8"
    )
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "base")
    (repo / "app" / "helper.py").unlink()
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "drop helper")

    target = swc_diff.load_git(repo, "HEAD~1", "HEAD", "app")
    static = swc_diff.static_pass(target)
    label, reason = swc_diff._static_line(
        "user.py", static["analysis"], set(static["deleted"]), static["deleted_imports"]
    )
    assert label == "UNKNOWN", "an import of a deleted module cannot be NO CALL PATH"
    assert "does not exist in the new revision" in reason
    # The deleted module itself is reported, and is never silently dropped.
    assert static["deleted"] == ["helper.py"]
    assert "helper.py" in static["files"]


def _git(repo: Path, *args: str) -> str:
    completed = subprocess.run(
        ["git", "-C", str(repo), *args], text=True, capture_output=True, check=False,
    )
    assert completed.returncode == 0, completed.stderr
    return completed.stdout

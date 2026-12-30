"""Static audit of what the page ships.

A Content-Security-Policy is only useful if the shipped code fits inside it. These
assertions keep the two in step: no inline script (the page policy forbids it), no
cross-origin URL anywhere (the worker policy forbids it), exactly one network call
site in the worker (the runtime itself), lockdown strictly before any submitted
code runs, and a hard timeout path that terminates the worker.
"""

import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"

INDEX = (WEB / "workspace.html").read_text(encoding="utf-8")
APP = (WEB / "app.js").read_text(encoding="utf-8")
IMPACT = (WEB / "impact.js").read_text(encoding="utf-8")
PROJECT = (WEB / "py" / "swc_project.py").read_text(encoding="utf-8")
WORKER = (WEB / "worker.js").read_text(encoding="utf-8")
ENGINE = (WEB / "py" / "swc_engine.py").read_text(encoding="utf-8")
GUARD = (WEB / "py" / "swc_guard.py").read_text(encoding="utf-8")


def test_page_has_no_inline_script_or_handlers():
    assert INDEX.count("<script") == 2
    assert '<script src="/app.js">' in INDEX
    assert '<script src="/impact.js">' in INDEX
    for pattern in ("onclick=", "onload=", "onsubmit=", "oninput=", "javascript:"):
        assert pattern not in INDEX, pattern


def test_page_and_scripts_reference_no_external_origin():
    for name, text in (("workspace.html", INDEX), ("app.js", APP), ("impact.js", IMPACT), ("worker.js", WORKER)):
        assert not re.search(r"https?://", text), f"{name} mentions an absolute URL"
        assert "//cdn" not in text, name


def test_worker_fetches_only_the_local_runtime():
    calls = re.findall(r"fetch\(([^)]*)\)", WORKER)
    assert calls, "worker should load its runtime from the app origin"
    for call in calls:
        assert "loadText(" in call or "url" in call
    assert "PYODIDE_DIR = '/vendor/pyodide/'" in WORKER
    for asset in ("/py/swc_engine.py", "/py/swc_project.py", "/py/swc_guard.py"):
        assert f"'{asset}'" in WORKER, asset
    # The impact view loads one prepared bundle from the app origin and nothing else.
    assert "const BUNDLE_URL = '/examples/index.json';" in IMPACT
    assert IMPACT.count("fetch(") == 1


def test_lockdown_happens_before_any_submitted_code_runs():
    boot = WORKER.index("function boot()")
    lockdown = WORKER.index("swc_guard.lock_down()", boot)
    compare_call = WORKER.index("swc_engine.compare_json(SWC_REQUEST_JSON)")
    assert lockdown < compare_call
    # The engine is imported first only so its own stdlib imports are not refused
    # by the audit hook; there is a comment saying so at the call site.
    engine_import = WORKER.index("import json, swc_engine, swc_project")
    assert engine_import < lockdown


def test_the_impact_engine_runs_only_after_lockdown():
    lockdown = WORKER.index("swc_guard.lock_down()")
    impact_call = WORKER.index("swc_project.impact_json(SWC_REQUEST_JSON)")
    assert lockdown < impact_call
    # The project analysis is an in-worker module, not a network or process tool.
    for module in ("socket", "ssl", "urllib", "http", "subprocess", "ctypes"):
        assert f"import {module}" not in PROJECT, module
        assert f"from {module}" not in PROJECT, module


def test_worker_verifies_its_own_lockdown_and_reports_leaks():
    assert "swc_guard.probe()" in WORKER
    assert "network_probe" in WORKER
    assert "leaked" in WORKER
    assert "sandbox network lockdown reported a leak" in APP


def test_guard_blocks_network_process_and_native_code():
    assert "sys.addaudithook" in GUARD
    for module in ("socket", "urllib", "pyodide.http", "subprocess", "ctypes"):
        assert f'"{module}"' in GUARD, module
    for event in ("os.system", "subprocess.Popen", "ctypes.dlopen"):
        assert f'"{event}"' in GUARD, event
    for api in ("fetch", "XMLHttpRequest", "WebSocket", "importScripts", "sendBeacon"):
        assert api in GUARD, api
    assert "pyodide.ffi import run_js" in GUARD


def test_engine_has_no_network_or_process_imports():
    for module in ("socket", "ssl", "urllib", "http.client", "subprocess", "ctypes", "asyncio"):
        assert f"import {module}" not in ENGINE, module
        assert f"from {module}" not in ENGINE, module


def test_the_impact_view_also_terminates_its_worker():
    assert "const RUN_TIMEOUT_MS = 12000;" in IMPACT
    assert "worker.terminate()" in IMPACT
    assert "new Worker(WORKER_URL)" in IMPACT
    finish = IMPACT[IMPACT.index("const finish = (result) => {"):IMPACT.index("const timer = setTimeout")]
    assert "worker.terminate()" in finish
    timer_block = IMPACT[IMPACT.index("const timer = setTimeout"):IMPACT.index("const onMessage =")]
    assert "terminated: true" in timer_block
    assert "ok: false" in timer_block


def test_the_impact_view_never_claims_complete_coverage():
    for text in (INDEX, IMPACT):
        assert "not complete impact coverage" in text
    for label in ("CHANGED", "LINKED", "UNKNOWN", "NO CALL PATH", "NOT EXERCISED"):
        assert label in INDEX, label
    assert "Reachable is not the same as affected" in INDEX
    assert "Reachability is not impact" in IMPACT


def test_the_impact_page_renders_only_what_the_engine_computed():
    """The page formats the result; it never parses Python or decides a label."""
    for forbidden in ("eval(", "new Function", "ast.parse", "import("):
        assert forbidden not in IMPACT, forbidden
    assert "staticChip(file.static)" in IMPACT
    assert "observedChip(file.observed)" in IMPACT
    for field in ("first_difference", "inputs_differing", "linked_but_unaffected",
                  "no_call_path_but_observed_changed"):
        assert field in IMPACT, field


def test_every_run_gets_a_new_worker_and_the_old_one_is_terminated():
    assert "RUN_TIMEOUT_MS = 6000" in APP
    assert "worker.terminate()" in APP
    assert "pool.take()" in APP
    assert "pool.discard(worker)" in APP
    # discard() must be on the completion path, not only on the timeout path.
    finish = APP[APP.index("const finish = (result) => {"):APP.index("const timer = setTimeout")]
    assert "pool.discard(worker)" in finish


def test_timeout_produces_not_tested_and_terminates_the_worker():
    timer_block = APP[APP.index("const timer = setTimeout"):APP.index("const onMessage =")]
    assert "verdict: 'NOT TESTED'" in timer_block
    assert "terminated: true" in timer_block
    assert "finish({" in timer_block
    assert "worker terminated" in APP


def test_three_verdicts_and_the_no_proof_caveat_are_visible_to_the_user():
    for text in ("DIFFERENT", "NO DIFFERENCE FOUND", "NOT TESTED"):
        assert text in INDEX
    assert "not proof of equivalence" in INDEX
    assert "not proof of equivalence" in APP
    assert "Unknown is not the same as safe" in APP


def test_single_run_action_requires_a_guess_and_edits_clear_it():
    assert 'runButton.disabled = false' in APP
    assert 'Choose same behaviour or different first.' in APP
    run_handler = APP[APP.index("runButton.addEventListener"):APP.index("/* --------------------------------------------------------------- rendering */")]
    assert 'if (!selected)' in run_handler
    assert 'lockedFingerprint = fingerprint()' in run_handler
    assert 'resetGuess(' in APP
    assert 'your guess and any previous result were cleared' in APP
    assert 'lockButton' not in APP
    assert 'lock-guess' not in INDEX


def test_examples_match_the_docker_prototype():
    """The three built-in examples must stay identical to src/swc/webapp.py."""
    reference = (ROOT / "src" / "swc" / "webapp.py").read_text(encoding="utf-8")
    for snippet in ("return max(0, value)", "return sorted(set(items))", "return sorted(items)"):
        assert snippet in reference
        assert snippet in APP


def test_built_page_references_the_vendored_runtime():
    assert "loadPyodide" in WORKER
    assert "indexURL: PYODIDE_DIR" in WORKER
    manifest = json.loads((ROOT / "package.json").read_text(encoding="utf-8"))
    assert manifest["dependencies"]["pyodide"] == "0.27.8", (
        "Pyodide 0.27.x is CPython 3.12, the same minor version as the Docker image "
        "(python:3.12-slim); changing it changes comparison semantics"
    )

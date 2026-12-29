"""Node-side checks: page logic in a DOM, and the real Pyodide sandbox probe.

These are wrappers so the whole verification story runs from one command. They
skip (rather than fail) when Node or the vendored runtime is missing, because the
Python test suite must stay usable without a JavaScript toolchain.
"""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
NODE = shutil.which("node")
VENDOR = ROOT / "web" / "vendor" / "pyodide" / "pyodide.js"

requires_node = pytest.mark.skipif(NODE is None, reason="node is not installed")
requires_runtime = pytest.mark.skipif(VENDOR is None, reason="run npm install && npm run vendor first")


def run_node(script: str, timeout: int = 300) -> subprocess.CompletedProcess:
    return subprocess.run(
        [NODE, str(ROOT / "tools" / script)],
        cwd=str(ROOT), text=True, capture_output=True, timeout=timeout, check=False,
    )


@requires_node
def test_page_logic_in_a_dom():
    completed = run_node("ui_smoke.mjs")
    assert completed.returncode == 0, completed.stdout + completed.stderr
    summary = json.loads(completed.stdout.strip().splitlines()[-1])
    assert summary["verdict"] == "PASS"
    assert summary["checks"] >= 18


@requires_node
@requires_runtime
def test_network_is_blocked_inside_pyodide_with_a_negative_control():
    completed = run_node("pyodide_probe.mjs")
    assert completed.returncode == 0, completed.stdout + completed.stderr
    summary = json.loads(completed.stdout[completed.stdout.index("{"):])
    # The control proves the probe can detect a leak; the locked run proves it did not.
    assert summary["control_canary_hits"] > 0, "control did not reach the canary; the probe is not measuring anything"
    assert summary["control_leaks"], "control reported no leaks; the probe cannot detect them"
    assert summary["locked_canary_hits"] == 0
    assert summary["locked_leaks"] == []
    assert summary["locked_blocked_probes"] >= 10
    assert "fetch" in summary["js_shadowed"]

    report = json.loads((ROOT / "data" / "pyodide_guard_probe.json").read_text(encoding="utf-8"))
    assert report["locked"]["canary_requests"] == 0
    assert all(item["outcome"] == "blocked" for item in report["locked"]["checks"])


@requires_node
def test_impact_view_logic_in_a_dom():
    """web/impact.js: tab switch, bundle fetch, guess gate, rendering, timeout."""
    import os
    import sys

    completed = subprocess.run(
        [NODE, str(ROOT / "tools" / "impact_smoke.mjs")],
        cwd=str(ROOT), text=True, capture_output=True, timeout=300, check=False,
        env={**os.environ, "SWC_PYTHON": sys.executable},
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr
    summary = json.loads(completed.stdout.strip().splitlines()[-1])
    assert summary["verdict"] == "PASS"
    assert summary["failed"] == []
    assert summary["checks"] >= 30


def _without_volatile(document):
    document = dict(document)
    document.pop("elapsed_ms", None)
    document.pop("runtime", None)
    return document


@requires_node
@requires_runtime
def test_impact_analysis_matches_pyodide():
    """The ast analysis and the traces must be identical in Pyodide and on CPython."""
    import swc_project

    completed = subprocess.run(
        [NODE, str(ROOT / "tools" / "pyodide_impact_runner.mjs")],
        cwd=str(ROOT), text=True, capture_output=True, timeout=300, check=False,
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr
    remote = json.loads(completed.stdout)
    assert remote["locked"] is True, "the parity run must happen with the audit hook installed"

    bundle = json.loads((ROOT / "web" / "examples" / "index.json").read_text(encoding="utf-8"))
    for example in bundle["examples"]:
        host = swc_project.impact(
            example["old"], example["new"], example["entry"],
            [item["args"] for item in example["inputs"]],
        )
        assert _without_volatile(json.loads(json.dumps(host))) == _without_volatile(
            remote["results"][example["key"]]
        ), f"{example['key']}: Pyodide {remote['runtime']['python']} and host CPython disagree"


@requires_node
@requires_runtime
def test_worker_glue_runs_the_impact_analysis_and_reports_its_sandbox():
    """web/worker.js itself, with postMessage/importScripts/fetch shimmed."""
    import swc_project

    completed = subprocess.run(
        [NODE, str(ROOT / "tools" / "pyodide_worker_impact.mjs"), "cart_pricing"],
        cwd=str(ROOT), text=True, capture_output=True, timeout=300, check=False,
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr
    payload = json.loads(completed.stdout)
    assert payload["ok"] is True
    assert payload["statuses"] == ["booting", "running"], "the page expects both status messages"

    result = payload["result"]
    sandbox = result.pop("sandbox")
    bundle = json.loads((ROOT / "web" / "examples" / "index.json").read_text(encoding="utf-8"))
    example = next(item for item in bundle["examples"] if item["key"] == "cart_pricing")
    host = swc_project.impact(
        example["old"], example["new"], example["entry"],
        [item["args"] for item in example["inputs"]],
    )
    assert _without_volatile(result) == _without_volatile(json.loads(json.dumps(host))), (
        "the worker returned something the engine did not compute"
    )

    assert sandbox["guard"]["audit_hook"] is True
    assert sandbox["network_probe"]["leaked"] == []
    assert sandbox["network_probe"]["checked"] >= 10
    assert "fetch" in sandbox["guard"]["js"]

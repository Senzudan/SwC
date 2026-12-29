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

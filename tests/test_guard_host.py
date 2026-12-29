"""The audit-hook layer of the sandbox, exercised for real in subprocesses.

Audit hooks are process-global and permanent, so they are installed in throwaway
interpreters here instead of the pytest process. The first test is the negative
control: without ``lock_down()`` the same probe reaches the network stack, so a
passing lockdown test cannot be vacuous.
"""

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PY_PATH = str(ROOT / "web" / "py")


def run_python(source: str) -> subprocess.CompletedProcess:
    environment = {**os.environ, "PYTHONPATH": PY_PATH}
    return subprocess.run(
        [sys.executable, "-I", "-c", source],
        text=True, capture_output=True, timeout=60, env=environment,
    )


def test_without_lockdown_network_modules_are_reachable():
    completed = run_python(
        "import socket, urllib.request, os\n"
        "print(json.dumps({'socket': True, 'urllib': True, 'system': hasattr(os, 'system')}))"
        if False else
        "import json, socket, urllib.request, os\n"
        "print(json.dumps({'socket': bool(socket), 'urllib': bool(urllib.request), 'system': hasattr(os, 'system')}))"
    )
    assert completed.returncode == 0, completed.stderr
    assert json.loads(completed.stdout) == {"socket": True, "urllib": True, "system": True}


def test_lockdown_refuses_network_and_process_modules():
    source = (
        "import json, sys\n"
        "sys.path.insert(0, 'web/py')\n"
        "import swc_guard\n"
        "report = json.loads(swc_guard.lock_down())\n"
        "outcomes = {}\n"
        "for name in ('socket', 'urllib.request', 'subprocess', 'ctypes'):\n"
        "    try:\n"
        "        __import__(name)\n"
        "    except BaseException as exc:\n"
        "        outcomes[name] = type(exc).__name__\n"
        "    else:\n"
        "        outcomes[name] = 'allowed'\n"
        "print(json.dumps({'report': report, 'outcomes': outcomes}))\n"
    )
    completed = run_python(source)
    assert completed.returncode == 0, completed.stderr
    payload = json.loads(completed.stdout)
    assert payload["report"]["audit_hook"] is True
    assert payload["report"]["js"].startswith("not available")
    for name in ("socket", "urllib.request", "subprocess", "ctypes"):
        assert payload["outcomes"][name] == "RuntimeError", payload["outcomes"]


def test_lockdown_refuses_os_system_even_when_reached_indirectly():
    source = (
        "import json, os, sys\n"
        "sys.path.insert(0, 'web/py')\n"
        "import swc_guard\n"
        "swc_guard.lock_down()\n"
        "try:\n"
        "    os.system('true')\n"
        "except BaseException as exc:\n"
        "    print(json.dumps({'type': type(exc).__name__, 'message': str(exc)}))\n"
        "else:\n"
        "    print(json.dumps({'type': 'allowed'}))\n"
    )
    completed = run_python(source)
    assert completed.returncode == 0, completed.stderr
    payload = json.loads(completed.stdout)
    assert payload["type"] == "RuntimeError"
    assert "sandbox" in payload["message"]


def test_probe_reports_no_leaks_after_lockdown_on_the_host():
    source = (
        "import json, sys\n"
        "sys.path.insert(0, 'web/py')\n"
        "import swc_guard\n"
        "swc_guard.lock_down()\n"
        "report = json.loads(swc_guard.probe())\n"
        "print(json.dumps({'leaked': report['leaked'], 'checks': len(report['checks'])}))\n"
    )
    completed = run_python(source)
    assert completed.returncode == 0, completed.stderr
    payload = json.loads(completed.stdout)
    assert payload["leaked"] == []
    assert payload["checks"] >= 10


def test_lockdown_is_idempotent():
    source = (
        "import json, sys\n"
        "sys.path.insert(0, 'web/py')\n"
        "import swc_guard\n"
        "first = json.loads(swc_guard.lock_down())\n"
        "second = json.loads(swc_guard.lock_down())\n"
        "print(json.dumps({'first': first['already_locked'], 'second': second['already_locked']}))\n"
    )
    completed = run_python(source)
    assert completed.returncode == 0, completed.stderr
    assert json.loads(completed.stdout) == {"first": False, "second": True}

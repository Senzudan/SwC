import os
import subprocess

import pytest

from swc import run_function
import swc.runner as runner


def test_infinite_loop_times_out():
    result = run_function("def f():\n    while True:\n        pass\n", "f", [])
    assert result == {"status": "timeout"}


def test_timeout_leaves_no_running_swc_container():
    result = run_function("def f():\n    while True:\n        pass\n", "f", [])
    assert result == {"status": "timeout"}
    listing = subprocess.run(
        ["docker", "ps", "-a", "--filter", "name=swc-run-", "--format", "{{.Names}}"],
        text=True,
        capture_output=True,
        check=True,
    )
    assert not [name for name in listing.stdout.splitlines() if name.startswith("swc-run-")]


def test_large_allocation_hits_memory_limit():
    result = run_function(
        "def f():\n    return bytearray(256 * 1024 * 1024)\n", "f", []
    )
    assert result["status"] == "exception"
    assert result["type"] == "MemoryLimitExceeded"


def test_filesystem_is_read_only():
    result = run_function(
        "def f():\n    open('/tmp/swc-write-test', 'w').write('x')\n",
        "f",
        [],
    )
    assert result["status"] == "exception"
    assert result["type"] == "OSError"
    assert "Read-only file system" in result["message"]


def test_network_is_unavailable():
    source = (
        "import socket\n"
        "def f():\n"
        "    return socket.create_connection(('1.1.1.1', 80), timeout=1)\n"
    )
    result = run_function(source, "f", [])
    assert result["status"] == "exception"
    assert result["type"] in {"OSError", "TimeoutError"}


def test_os_system_cannot_write_to_container_filesystem():
    source = "import os\ndef f():\n    return os.system('touch /tmp/swc-os-system-test')\n"
    result = run_function(source, "f", [])
    assert result["status"] == "value"
    assert result["value"] == 256


def test_syntax_error_is_returned():
    result = run_function("def f(:\n    pass\n", "f", [])
    assert result["status"] == "exception"
    assert result["type"] == "SyntaxError"
    assert "invalid syntax" in result["message"]


def test_valid_function_returns_value():
    result = run_function("def add(a, b):\n    return a + b\n", "add", [2, 3])
    assert result["status"] == "value"
    assert result["value"] == 5


def test_set_tuple_and_bool_int_keep_distinct_fingerprints():
    set_result = run_function("def f():\n    return {1, 2}\n", "f", [])
    tuple_result = run_function("def f():\n    return (1, 2)\n", "f", [])
    list_result = run_function("def f():\n    return [1, 2]\n", "f", [])
    bool_result = run_function("def f():\n    return True\n", "f", [])
    int_result = run_function("def f():\n    return 1\n", "f", [])
    assert set_result["fingerprint"][0] == "set"
    assert tuple_result["fingerprint"][0] == "tuple"
    assert list_result["fingerprint"][0] == "list"
    assert bool_result["fingerprint"] != int_result["fingerprint"]


def test_stdout_is_captured_in_result():
    result = run_function("def f():\n    print('observed')\n    return 1\n", "f", [])
    assert result["stdout"] == "observed\n"


def test_unsupported_return_type_is_explicit():
    result = run_function("def f():\n    return object()\n", "f", [])
    assert result["status"] == "unsupported"


def test_sandbox_cannot_see_docker_socket_or_swc_secrets(monkeypatch):
    monkeypatch.setenv("SWC_LLM_API_KEY", "host-only-test-secret")
    monkeypatch.setenv("SWC_LLM_MODEL", "host-only-test-model")
    monkeypatch.setenv("SWC_LLM_BASE_URL", "https://host-only.invalid")
    source = """import os

def f():
    return {'socket': os.path.exists('/var/run/docker.sock'),
            'env': {k: os.environ.get(k) for k in os.environ if k.startswith('SWC_LLM_')}}
"""
    result = run_function(source, "f", [])
    assert result["status"] == "value"
    assert result["value"] == {"socket": False, "env": {}}


def test_sandbox_cannot_access_host_file(tmp_path):
    secret_file = tmp_path / "swc-host-canary"
    secret_file.write_text("host-only-canary-data", encoding="utf-8")
    source = f"""def f():
    try:
        return open({str(secret_file)!r}).read()
    except OSError as exc:
        return type(exc).__name__
"""
    result = run_function(source, "f", [])
    assert result["status"] == "value"
    assert result["value"] == "FileNotFoundError"


def test_sandbox_cannot_reach_network():
    source = """import socket

def f():
    try:
        socket.create_connection(('1.1.1.1', 80), timeout=1)
    except OSError as exc:
        return type(exc).__name__
    return 'connected'
"""
    result = run_function(source, "f", [])
    assert result["status"] == "value"
    assert result["value"] != "connected"


def test_sandbox_code_runs_in_inner_container_not_outer_process():
    source = """def f():
    args = open('/proc/1/cmdline', 'rb').read().split(bytes([0]))[:3]
    return [part.decode(errors='replace') for part in args if part]
"""
    result = run_function(source, "f", [])
    assert result["status"] == "value"
    assert os.path.basename(result["value"][0]).startswith("python")
    assert result["value"][1:3] == ["-I", "-c"]


def test_timeout_cleanup_still_removes_if_docker_kill_times_out(monkeypatch):
    calls = []

    def fake_run(command, **kwargs):
        calls.append(command)
        if command[:2] == ["docker", "run"]:
            raise subprocess.TimeoutExpired(command, kwargs.get("timeout", 0))
        if command[:2] == ["docker", "kill"]:
            raise subprocess.TimeoutExpired(command, kwargs.get("timeout", 0))
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    monkeypatch.setattr(runner.subprocess, "run", fake_run)
    result = run_function("def f():\n    while True: pass\n", "f", [])
    assert result == {"status": "timeout"}
    name = next(arg for arg in calls[0] if arg.startswith("swc-run-"))
    assert ["docker", "rm", "--force", name] in calls


def test_sandbox_docker_arguments_exclude_host_access(monkeypatch):
    calls = []

    def fake_run(command, **kwargs):
        calls.append(command)
        if command[:2] == ["docker", "run"]:
            return subprocess.CompletedProcess(command, 0, stdout='{"status":"value","value":1}', stderr="")
        return subprocess.CompletedProcess(command, 0, stdout="false\n", stderr="")

    monkeypatch.setattr(runner.subprocess, "run", fake_run)
    assert run_function("def f():\n    return 1\n", "f", []) == {"status": "value", "value": 1}
    command = calls[0]
    assert command[command.index("--network") + 1] == "none"
    assert "--read-only" in command
    assert command[command.index("--user") + 1] == "65534:65534"
    assert "--mount" not in command and "-v" not in command
    assert "--env" not in command and "-e" not in command
    assert "/var/run/docker.sock" not in command

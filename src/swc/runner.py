"""Execute a Python function in a constrained Docker container."""

from __future__ import annotations

import json
import subprocess
import uuid
from typing import Any


_IMAGE = "swc-python:phase0"
_TIMEOUT_SECONDS = 5
_MEMORY_LIMIT = "64m"
_PIDS_LIMIT = "32"
_CONTAINER_PROGRAM = r'''
import contextlib
import io
import json
import sys

def tag(v):
    """Type-preserving form of a value, so set/tuple/list and 1/True stay distinct."""
    kind = type(v).__name__
    if v is None or type(v) in (bool, int, str):
        return [kind, v]
    if type(v) is float:
        return [kind, repr(v)]
    if type(v) in (list, tuple):
        return [kind, [tag(x) for x in v]]
    if type(v) in (set, frozenset):
        return [kind, sorted(json.dumps(tag(x)) for x in v)]
    if type(v) is dict:
        return [kind, sorted([json.dumps(tag(k)), tag(x)] for k, x in v.items())]
    raise ValueError("unsupported value type: " + kind)

request = json.load(sys.stdin)
namespace = {"__name__": "__sandbox__"}
args = request["args"]
before = json.loads(json.dumps(args))
printed = io.StringIO()
try:
    with contextlib.redirect_stdout(printed), contextlib.redirect_stderr(io.StringIO()):
        exec(compile(request["source"], "<submitted-function>", "exec"), namespace)
        function = namespace[request["function_name"]]
        value = function(*args)
    try:
        fingerprint = tag(value)
        try:
            json.dumps(value)
            shown = value
        except (TypeError, ValueError):
            shown = repr(value)
        result = {"status": "value", "value": shown, "fingerprint": fingerprint}
    except ValueError as exc:
        result = {"status": "unsupported", "message": str(exc)}
    if request.get("observe_mutation"):
        result.update({
            "return_type": type(value).__name__,
            "input_after": args,
            "mutated": args != before,
        })
    result["stdout"] = printed.getvalue()[:2000]
    encoded = json.dumps(result)
except BaseException as exc:
    result = {
        "status": "exception",
        "type": type(exc).__name__,
        "message": str(exc),
        "stdout": printed.getvalue()[:2000],
    }
    if request.get("observe_mutation"):
        result.update({"input_after": args, "mutated": args != before})
    encoded = json.dumps(result)
sys.__stdout__.write(encoded + "\n")
'''


def run_function(
    source: str,
    function_name: str,
    args: list[Any],
    *,
    observe_mutation: bool = False,
) -> dict[str, Any]:
    """Run source-defined function with positional args and return a JSON result.

    The Docker image ``swc-python:phase0`` must already exist. The function code
    runs with networking disabled, a read-only root filesystem, an unprivileged
    UID, a 64 MiB memory limit, a 32-process limit, and a five-second wall timeout.
    """
    if not isinstance(source, str):
        raise TypeError("source must be a string")
    if not isinstance(function_name, str):
        raise TypeError("function_name must be a string")
    if not isinstance(args, list):
        raise TypeError("args must be a list of positional arguments")

    request = json.dumps(
        {
            "source": source,
            "function_name": function_name,
            "args": args,
            "observe_mutation": observe_mutation,
        }
    )
    name = f"swc-run-{uuid.uuid4().hex}"
    command = [
        "docker", "run", "--name", name, "--interactive",
        "--network", "none",
        "--read-only",
        "--user", "65534:65534",
        "--memory", _MEMORY_LIMIT,
        "--memory-swap", _MEMORY_LIMIT,
        "--pids-limit", _PIDS_LIMIT,
        "--cap-drop", "ALL",
        "--security-opt", "no-new-privileges",
        _IMAGE,
        "python", "-I", "-c", _CONTAINER_PROGRAM,
    ]

    try:
        completed = subprocess.run(
            command,
            input=request,
            text=True,
            capture_output=True,
            timeout=_TIMEOUT_SECONDS,
            check=False,
        )
    except subprocess.TimeoutExpired:
        _cleanup(name, kill=True)
        return {"status": "timeout"}
    except FileNotFoundError as exc:
        raise RuntimeError("Docker CLI is unavailable; no fallback is permitted") from exc

    try:
        inspected = subprocess.run(
            ["docker", "inspect", "--format={{.State.OOMKilled}}", name],
            text=True,
            capture_output=True,
            timeout=3,
            check=False,
        )
        if inspected.returncode == 0 and inspected.stdout.strip() == "true":
            return {
                "status": "exception",
                "type": "MemoryLimitExceeded",
                "message": "container exceeded its memory limit",
            }
        if completed.returncode != 0:
            return {
                "status": "exception",
                "type": "ContainerError",
                "message": completed.stderr.strip() or f"container exited with {completed.returncode}",
            }
        try:
            return json.loads(completed.stdout)
        except json.JSONDecodeError as exc:
            raise RuntimeError(
                f"sandbox returned invalid output: {completed.stdout!r}"
            ) from exc
    finally:
        _cleanup(name, kill=False)


def _cleanup(name: str, *, kill: bool) -> None:
    if kill:
        try:
            subprocess.run(
                ["docker", "kill", name],
                text=True,
                capture_output=True,
                timeout=3,
                check=False,
            )
        except (subprocess.TimeoutExpired, OSError):
            # Still attempt removal: cleanup must not stop at a failed kill.
            pass
    try:
        subprocess.run(
            ["docker", "rm", "--force", name],
            text=True,
            capture_output=True,
            timeout=3,
            check=False,
        )
    except (subprocess.TimeoutExpired, OSError):
        # If Docker itself remains unreachable, cleanup cannot be confirmed.
        pass

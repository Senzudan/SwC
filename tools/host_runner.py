"""Reference-side runner for the differential run.

Docker is not available in this environment, so the reference implementation runs
the *same* program the container runs — ``src/swc/runner.py::_CONTAINER_PROGRAM``
— in a plain subprocess. Container isolation is lost (that is a real limit of this
harness and is stated in the report); comparison semantics are not, because the
program, its JSON protocol and its per-evaluation process lifetime are identical.
"""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
TIMEOUT_SECONDS = 5.0


def container_program() -> str:
    path = ROOT / "src" / "swc" / "runner.py"
    spec = importlib.util.spec_from_file_location("swc_runner_reference", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module._CONTAINER_PROGRAM


PROGRAM = container_program()


def run_function(
    source: str,
    function_name: str,
    args: list[Any],
    *,
    observe_mutation: bool = False,
) -> dict[str, Any]:
    """Same contract as ``swc.runner.run_function``, without the container."""
    request = json.dumps(
        {
            "source": source,
            "function_name": function_name,
            "args": args,
            "observe_mutation": observe_mutation,
        }
    )
    try:
        completed = subprocess.run(
            [sys.executable, "-I", "-c", PROGRAM],
            input=request,
            text=True,
            capture_output=True,
            timeout=TIMEOUT_SECONDS,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return {"status": "timeout"}
    if completed.returncode != 0:
        return {
            "status": "exception",
            "type": "ContainerError",
            "message": completed.stderr.strip() or f"exited with {completed.returncode}",
        }
    return json.loads(completed.stdout)


if __name__ == "__main__":
    payload = json.load(sys.stdin)
    print(json.dumps(run_function(**payload)))

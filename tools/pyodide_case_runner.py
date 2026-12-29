"""In-Pyodide harness for one corpus case.

Loaded into the Python runtime by tools/pyodide_case_runner.mjs. It evaluates both
versions of a case on every corpus input three ways:

* the exact container program (``_CONTAINER_PROGRAM`` from src/swc/runner.py),
* the browser engine's ``evaluate``,
* the browser engine's ``compare`` (one verdict per case).

That separation is what makes the differential report interpretable: a mismatch
between the two container-program runs is a runtime difference (CPython 3.11 vs
Pyodide's CPython 3.12), while a mismatch between the container program and the
engine inside Pyodide is a port defect.
"""

from __future__ import annotations

import io
import json
import sys

import swc_engine


def run_case(payload_json: str, extra_json: str = "{}") -> str:
    payload = json.loads(payload_json)
    program = payload["container_program"]
    function_name = payload["function_name"]
    rows = []
    for args in payload["inputs"]:
        rows.append({
            "args": args,
            "container": {
                "old": _run_program(program, payload["old"], function_name, args),
                "new": _run_program(program, payload["new"], function_name, args),
            },
            "engine": {
                "old": swc_engine.evaluate(payload["old"], function_name, list(args), observe_mutation=True),
                "new": swc_engine.evaluate(payload["new"], function_name, list(args), observe_mutation=True),
            },
        })
    verdict = swc_engine.compare(
        payload["old"],
        payload["new"],
        function_name,
        seed=payload["seed"],
        max_examples=payload["max_examples"],
        fixed_inputs=payload["fixed_inputs"],
    )
    document = {
        "case": payload["case"],
        "runtime": swc_engine.runtime_info(),
        "rows": rows,
        "verdict": verdict,
    }
    document.update(json.loads(extra_json))
    return json.dumps(document)


def _run_program(program: str, source: str, function_name: str, args: list) -> dict:
    request = json.dumps({
        "source": source,
        "function_name": function_name,
        "args": args,
        "observe_mutation": True,
    })
    buffer = io.StringIO()
    saved_stdin, saved_stdout = sys.stdin, sys.__stdout__
    sys.stdin = io.StringIO(request)
    sys.__stdout__ = buffer
    try:
        exec(compile(program, "<container-program>", "exec"), {"__name__": "__main__"})
    finally:
        sys.stdin = saved_stdin
        sys.__stdout__ = saved_stdout
    return json.loads(buffer.getvalue())

"""Evidence parity: the in-browser evaluator vs the program the Docker runner executes.

``src/swc/runner.py`` defines ``_CONTAINER_PROGRAM``: the exact Python source that
runs inside the container for every evaluation. This test feeds identical JSON
requests to that program (on the host interpreter) and to
``swc_engine.evaluate`` (the in-browser evaluator), and demands identical
evidence dicts. Any drift here means the browser would report something the
Docker implementation would not.
"""

import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

import swc_engine

ROOT = Path(__file__).resolve().parents[1]


def _load_container_program() -> str:
    path = ROOT / "src" / "swc" / "runner.py"
    spec = importlib.util.spec_from_file_location("swc_runner_for_parity", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module._CONTAINER_PROGRAM


CONTAINER_PROGRAM = _load_container_program()


def run_container(source: str, function_name: str, args: list, observe_mutation: bool = True) -> dict:
    request = json.dumps({
        "source": source,
        "function_name": function_name,
        "args": args,
        "observe_mutation": observe_mutation,
    })
    completed = subprocess.run(
        [sys.executable, "-I", "-c", CONTAINER_PROGRAM],
        input=request, text=True, capture_output=True, timeout=60, check=False,
    )
    assert completed.returncode == 0, completed.stderr
    return json.loads(completed.stdout)


DISPLAY_ONLY_KEYS = {"value_repr"}


def without_display_only(result: dict) -> dict:
    """Drop fields the browser adds for show, not for judgement."""
    return {key: value for key, value in result.items() if key not in DISPLAY_ONLY_KEYS}


def canonical(result: dict) -> str:
    """Compare evidence the way the page does: JSON, with addresses normalised.

    The Docker path always crosses a JSON boundary, so tuples arrive as lists and
    non-string dict keys arrive as strings. Normalising both sides through JSON
    compares what the two implementations actually report, and masks nothing that
    the signature keeps: type tags, stdout, mutation and exception text.
    """
    text = json.dumps(json.loads(json.dumps(without_display_only(result), default=str)), sort_keys=True)
    return re.sub(r"0x[0-9a-fA-F]+", "0x?", text)


CASES = {
    "int": ("def f(a):\n    return a + 1\n", "f", [41]),
    "float": ("def f(a):\n    return a / 3\n", "f", [1.0]),
    "float_nan": ("def f():\n    return float('nan')\n", "f", []),
    "float_inf": ("def f():\n    return float('inf')\n", "f", []),
    "bool": ("def f():\n    return 1 == 1\n", "f", []),
    "bool_vs_int": ("def f():\n    return True\n", "f", []),
    "none": ("def f():\n    return None\n", "f", []),
    "str_unicode": ("def f(s):\n    return s.upper()\n", "f", ["straße 🙂"]),
    "bytes": ("def f():\n    return b'abc'\n", "f", []),
    "list": ("def f(a):\n    return [x * 2 for x in a]\n", "f", [[1, 2, 3]]),
    "tuple_vs_list": ("def f():\n    return (1, 2)\n", "f", []),
    "set": ("def f():\n    return {3, 1, 2}\n", "f", []),
    "frozenset": ("def f():\n    return frozenset({1, 2})\n", "f", []),
    "nested_dict": ("def f():\n    return {'a': [1, {'b': (2, 3)}], 'c': {4}}\n", "f", []),
    "mutation": ("def f(items):\n    items.append(9)\n    return items\n", "f", [[1]]),
    "no_mutation": ("def f(items):\n    return sorted(items)\n", "f", [[2, 1]]),
    "stdout": ("def f():\n    print('hi')\n    print('there')\n    return 1\n", "f", []),
    "stdout_then_raise": ("def f():\n    print('before')\n    raise ValueError('boom')\n", "f", []),
    "zero_division": ("def f(a):\n    return 1 / a\n", "f", [0]),
    "key_error": ("def f():\n    return {}['missing']\n", "f", []),
    "address_in_message": ("def f():\n    class Thing: pass\n    raise TypeError(Thing())\n", "f", []),
    "system_exit": ("def f():\n    raise SystemExit(3)\n", "f", []),
    "custom_exception": ("def f():\n    raise RuntimeError('custom', 42)\n", "f", []),
    "unsupported_return": ("def f():\n    class Thing: pass\n    return Thing()\n", "f", []),
    "generator_return": ("def f():\n    return (x for x in range(3))\n", "f", []),
    "syntax_error": ("def f(:\n    pass\n", "f", []),
    "name_error": ("def f():\n    return undefined_name\n", "f", []),
    "recursion": ("def f(n):\n    return f(n + 1)\n", "f", [0]),
    "big_int": ("def f(a):\n    return a * a\n", "f", [2**61 + 1]),
    "huge_int_str": ("def f():\n    return 10 ** 40\n", "f", []),
    "dict_mixed_keys": ("def f():\n    return {1: 'a', 'b': 2}\n", "f", []),
    "deep_list": ("def f():\n    return [[[[1]]]]\n", "f", []),
    "empty_containers": ("def f():\n    return [[], (), {}, set()]\n", "f", []),
    "class_definition": (
        "class Counter:\n"
        "    def __init__(self):\n        self.value = 0\n"
        "    def bump(self):\n        self.value += 1\n        return self.value\n"
        "def f():\n    return Counter().bump()\n",
        "f", [],
    ),
    "closure": (
        "def make(n):\n    def inner(x):\n        return x + n\n    return inner\n"
        "def f():\n    return make(2)(3)\n",
        "f", [],
    ),
    "print_returns_none": ("def f():\n    return print('x')\n", "f", []),
}


@pytest.mark.parametrize("name", sorted(CASES))
def test_engine_matches_container_program(name):
    source, function_name, args = CASES[name]
    expected = run_container(source, function_name, args)
    actual = swc_engine.evaluate(source, function_name, args, observe_mutation=True)
    assert canonical(actual) == canonical(expected), name


@pytest.mark.parametrize("name", sorted(CASES))
def test_outcome_signatures_match(name):
    source, function_name, args = CASES[name]
    expected = run_container(source, function_name, args)
    actual = swc_engine.evaluate(source, function_name, args, observe_mutation=True)
    assert swc_engine.signature(actual) == swc_engine.signature(expected), name


@pytest.mark.parametrize("name", ["int", "list", "mutation"])
def test_without_mutation_observation(name):
    source, function_name, args = CASES[name]
    expected = run_container(source, function_name, args, observe_mutation=False)
    actual = swc_engine.evaluate(source, function_name, args, observe_mutation=False)
    assert canonical(actual) == canonical(expected), name


def test_signature_matches_reference_implementation():
    """Compare with swc.compare._outcome_signature without importing the package."""
    path = ROOT / "src" / "swc" / "compare.py"
    source = path.read_text(encoding="utf-8")
    assert "_freeze(result.get(\"fingerprint\"))" in source
    assert 're.sub(r"0x[0-9a-fA-F]+", "0x?", result.get("message", ""))' in source
    result = {"status": "value", "return_type": "int", "fingerprint": ["int", 1], "stdout": "", "input_after": []}
    assert json.dumps(swc_engine.signature(result), default=str) == json.dumps(
        ("value", "int", ("int", 1), "", ()), default=str
    )

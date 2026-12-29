"""Contract tests for the Pyodide-side engine (web/py/swc_engine.py).

These mirror tests/test_compare.py, which pins the Docker implementation, and
add the guarantees the browser runtime has to keep: a fresh interpreter state per
evaluation, deterministic verdicts for a given seed, and the three verdicts
staying distinct.
"""

import builtins
import json

import pytest

import swc_engine


def test_detects_difference_and_reports_seed():
    result = swc_engine.compare(
        "def f(value: int):\n    return value\n",
        "def f(value: int):\n    return value + 1\n",
        "f",
        seed=42,
        max_examples=10,
    )
    assert result["verdict"] == "DIFFERENT"
    assert result["seed"] == 42
    assert result["smallest_differing_input"] == [0]


def test_return_type_and_mutation_are_differences():
    left = {
        "status": "value", "value": 1, "return_type": "int",
        "input_after": [[1]], "mutated": False,
    }
    right = {
        "status": "value", "value": 1, "return_type": "bool",
        "input_after": [[1, 2]], "mutated": True,
    }
    assert swc_engine.signature(left) != swc_engine.signature(right)


def test_stdout_is_a_difference():
    left = {"status": "value", "return_type": "int", "fingerprint": ["int", 1], "stdout": "a\n"}
    right = {"status": "value", "return_type": "int", "fingerprint": ["int", 1], "stdout": "b\n"}
    assert swc_engine.signature(left) != swc_engine.signature(right)


def test_unannotated_function_uses_fixed_input_type():
    result = swc_engine.compare(
        "def f(values):\n    return values\n",
        "def f(values):\n    return list(reversed(values))\n",
        "f",
        seed=7,
        max_examples=10,
        fixed_inputs=[[[1, 2]]],
    )
    assert result["verdict"] == "DIFFERENT"
    assert result["smallest_differing_input"] == [[1, 2]]


def test_unsupported_signature_returns_not_tested():
    result = swc_engine.compare(
        "def f(*values):\n    return values\n",
        "def f(*values):\n    return values\n",
        "f",
    )
    assert result["verdict"] == "NOT TESTED"
    assert "positional" in result["reason"]


def test_missing_package_is_not_tested_not_no_difference():
    result = swc_engine.compare(
        "import numpy\ndef f():\n    return 1\n",
        "def f():\n    return 1\n",
        "f",
    )
    assert result["verdict"] == "NOT TESTED"
    assert "ModuleNotFoundError" in result["reason"]


def test_arity_mismatch_is_not_tested():
    result = swc_engine.compare(
        "def f(a):\n    return a\n",
        "def f(a, b):\n    return a\n",
        "f",
    )
    assert result["verdict"] == "NOT TESTED"
    assert "arity" in result["reason"]


def test_equivalent_functions_report_no_difference_found_not_equivalence():
    result = swc_engine.compare(
        "def f(value: int):\n    return value + 0\n",
        "def f(value: int):\n    return value\n",
        "f",
        seed=3,
        max_examples=12,
    )
    assert result["verdict"] == "NO DIFFERENCE FOUND"
    assert result["inputs_tried"] > 0
    assert result["tested_inputs"]
    # The wording matters: the verdict claims observation, not proof.
    assert "No differing input among" in result["detail"]


def test_same_seed_and_inputs_give_identical_verdicts():
    kwargs = dict(seed=20250617, max_examples=20)
    first = swc_engine.compare(
        "def f(items: list[int]):\n    return list(dict.fromkeys(items))\n",
        "def f(items: list[int]):\n    return sorted(set(items))\n",
        "f", **kwargs,
    )
    second = swc_engine.compare(
        "def f(items: list[int]):\n    return list(dict.fromkeys(items))\n",
        "def f(items: list[int]):\n    return sorted(set(items))\n",
        "f", **kwargs,
    )
    assert json.dumps(first, sort_keys=True) == json.dumps(second, sort_keys=True)


def test_differing_input_really_reproduces_the_difference():
    result = swc_engine.compare(
        "def f(value: int):\n    return value > 0\n",
        "def f(value: int):\n    return value >= 0\n",
        "f",
        seed=11,
        max_examples=20,
    )
    assert result["verdict"] == "DIFFERENT"
    args = result["smallest_differing_input"]
    old = swc_engine.evaluate("def f(value: int):\n    return value > 0\n", "f", list(args), observe_mutation=True)
    new = swc_engine.evaluate("def f(value: int):\n    return value >= 0\n", "f", list(args), observe_mutation=True)
    assert swc_engine.signature(old) != swc_engine.signature(new)
    assert old == result["old"]
    assert new == result["new"]


def test_each_evaluation_starts_from_a_clean_interpreter_state():
    leak = (
        "import builtins, sys\n"
        "builtins.LEAKED_BY_FIRST_RUN = True\n"
        "sys.modules['leaked_module'] = object()\n"
        "def f():\n    return 1\n"
    )
    swc_engine.evaluate(leak, "f", [])
    assert not hasattr(builtins, "LEAKED_BY_FIRST_RUN")
    assert "leaked_module" not in __import__("sys").modules
    probe = swc_engine.evaluate(
        "import builtins, sys\n"
        "def f():\n"
        "    return [hasattr(builtins, 'LEAKED_BY_FIRST_RUN'), 'leaked_module' in sys.modules]\n",
        "f", [],
    )
    assert probe["value"] == [False, False]


def test_stdout_is_captured_and_does_not_leak_to_the_host():
    captured = swc_engine.evaluate("def f():\n    print('hello')\n    return 1\n", "f", [])
    assert captured["stdout"] == "hello\n"


def test_value_that_cannot_be_json_encoded_is_shown_as_repr():
    result = swc_engine.evaluate("def f():\n    return {1, 2}\n", "f", [])
    assert result["status"] == "value"
    assert result["fingerprint"][0] == "set"
    assert result["value"].startswith("{")


@pytest.mark.parametrize("bad", [0, -1])
def test_non_positive_max_examples_is_not_tested(bad):
    result = swc_engine.compare("def f():\n    return 1\n", "def f():\n    return 2\n", "f", max_examples=bad)
    assert result["verdict"] == "NOT TESTED"
    assert result["reason"] == "max_examples must be positive"


def test_compare_json_round_trip():
    payload = json.dumps({
        "old": "def f(a: int):\n    return a\n",
        "new": "def f(a: int):\n    return a + 1\n",
        "function_name": "f",
        "seed": 5,
        "max_examples": 8,
    })
    result = json.loads(swc_engine.compare_json(payload))
    assert result["verdict"] == "DIFFERENT"
    assert result["engine"] == "swc_engine"
    assert result["runtime"]["python"]


def test_unannotated_dict_parameter_is_supported():
    """Regression: dict keys must be hashable or the generator crashes."""
    result = swc_engine.compare(
        "def f(data):\n    data.setdefault('mode', 'safe')\n    return data\n",
        "def f(data):\n    result = dict(data)\n    result.setdefault('mode', 'safe')\n    return result\n",
        "f",
        seed=1,
        fixed_inputs=[[{"x": 1}]],
    )
    assert result["verdict"] == "DIFFERENT"
    assert result["old"]["mutated"] is True
    assert result["new"]["mutated"] is False


def test_parameterised_dict_hint_generates_hashable_keys():
    result = swc_engine.compare(
        "def f(box: dict[str, list[int]]):\n    return {k: sorted(v) for k, v in box.items()}\n",
        "def f(box: dict[str, list[int]]):\n    return dict(box)\n",
        "f",
        seed=4,
    )
    assert result["verdict"] == "DIFFERENT"
    assert isinstance(result["smallest_differing_input"][0], dict)


def test_strategy_summary_reflects_the_inputs_actually_used():
    result = swc_engine.compare(
        "def f(items):\n    return len(items)\n",
        "def f(items):\n    return sum(1 for _ in items)\n",
        "f",
        seed=2,
        fixed_inputs=[[[1, 2]]],
    )
    assert result["strategy"][0]["annotation"] is None
    assert "typed from your input" in result["strategy"][0]["kind"]
    assert result["strategy"][0]["edge_values"][0] == []

from hypothesis import given

from swc.compare import _arguments_strategy, _outcome_signature, compare


def test_compare_detects_different_result_and_reports_seed():
    result = compare(
        "def f(value: int):\n    return value\n",
        "def f(value: int):\n    return value + 1\n",
        "f",
        seed=42,
        max_examples=10,
    )
    assert result["verdict"] == "DIFFERENT"
    assert result["seed"] == 42
    assert result["smallest_differing_input"] == [0]


def test_compare_return_type_and_mutation_are_differences():
    left = {
        "status": "value", "value": 1, "return_type": "int",
        "input_after": [[1]], "mutated": False,
    }
    right = {
        "status": "value", "value": 1, "return_type": "bool",
        "input_after": [[1, 2]], "mutated": True,
    }
    assert _outcome_signature(left) != _outcome_signature(right)


def test_unannotated_function_uses_fixed_example_type():
    result = compare(
        "def f(values):\n    return values\n",
        "def f(values):\n    return list(reversed(values))\n",
        "f",
        seed=7,
        max_examples=10,
        fixed_inputs=[[[1, 2]]],
    )
    assert result["verdict"] == "DIFFERENT"
    assert result["smallest_differing_input"] == [[1, 2]]


@given(_arguments_strategy(
    "def f(items: list[int]):\n    return items\n",
    "def f(items: list[int]):\n    return items\n",
    "f",
    [],
))
def test_generic_list_int_hint_generates_integer_elements(args):
    (items,) = args
    assert isinstance(items, list)
    assert all(type(item) is int for item in items)


def test_stdout_and_type_fingerprints_are_differences():
    left = {"status": "value", "return_type": "int", "fingerprint": ["int", 1], "stdout": "a\n"}
    right = {"status": "value", "return_type": "int", "fingerprint": ["int", 1], "stdout": "b\n"}
    assert _outcome_signature(left) != _outcome_signature(right)


def test_unsupported_signature_returns_not_tested():
    result = compare(
        "def f(*values):\n    return values\n",
        "def f(*values):\n    return values\n",
        "f",
    )
    assert result["verdict"] == "NOT TESTED"
    assert "positional" in result["reason"]

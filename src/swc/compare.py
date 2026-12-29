"""Deterministic black-box comparison backed by Hypothesis and Docker."""

from __future__ import annotations

import ast
import copy
import random
import re
from typing import Any

from hypothesis import HealthCheck, find, settings
from hypothesis import strategies as st
from hypothesis.errors import NoSuchExample

from .runner import run_function


DEFAULT_MAX_EXAMPLES = 20


def compare(
    old: str,
    new: str,
    function_name: str,
    *,
    seed: int = 0,
    max_examples: int = DEFAULT_MAX_EXAMPLES,
    fixed_inputs: list[list[Any]] | None = None,
) -> dict[str, Any]:
    """Compare two source snippets. Inputs are positional argument lists.

    Function annotations are parsed statically; the source is executed only by
    ``run_function`` inside the restricted Docker container. Unannotated
    parameters use the corresponding fixed input's type when available.
    """
    if not isinstance(seed, int):
        return _not_tested(seed, "seed must be an integer")
    if max_examples <= 0:
        return _not_tested(seed, "max_examples must be positive")
    fixed_inputs = fixed_inputs or []
    try:
        strategy = _arguments_strategy(old, new, function_name, fixed_inputs)
    except (SyntaxError, ValueError, TypeError) as exc:
        return _not_tested(seed, f"could not derive input strategies: {type(exc).__name__}: {exc}")

    checks = 0

    def differs(args: tuple[Any, ...]) -> bool:
        nonlocal checks
        checks += 1
        values = list(args)
        old_result = run_function(
            old, function_name, copy.deepcopy(values), observe_mutation=True
        )
        new_result = run_function(
            new, function_name, copy.deepcopy(values), observe_mutation=True
        )
        for side, result in (("old", old_result), ("new", new_result)):
            if result.get("status") == "timeout":
                raise RuntimeError(f"{side} version timed out in the sandbox")
            if result.get("type") in {"ContainerError", "ImportError", "ModuleNotFoundError"}:
                raise RuntimeError(
                    f"{side} version is unsupported in the sandbox: {result.get('type')}: {result.get('message', '')}"
                )
            if result.get("status") not in {"value", "exception"}:
                raise RuntimeError(f"{side} sandbox execution unavailable: {result}")
        return _outcome_signature(old_result) != _outcome_signature(new_result)

    try:
        parameter_hints = _function_parameters(old, function_name)
        parameter_count = len(parameter_hints)
        baseline = next(
            (args for args in fixed_inputs if len(args) == parameter_count),
            None,
        )
        fixed = [
            tuple(args)
            for args in fixed_inputs
            if len(args) == parameter_count
            and all(
                _fixed_value_matches(value, hint, baseline[index] if baseline is not None else None)
                for index, (value, hint) in enumerate(zip(args, parameter_hints))
            )
        ]
        differing_fixed = [candidate for candidate in fixed if differs(candidate)]
        search_strategy = (
            st.one_of(st.sampled_from(differing_fixed), strategy)
            if differing_fixed
            else strategy
        )
        example = find(
            search_strategy,
            differs,
            settings=settings(
                max_examples=max(max_examples, len(fixed) * 3),
                database=None,
                deadline=None,
                derandomize=False,
                suppress_health_check=list(HealthCheck),
            ),
            random=random.Random(seed),
        )
    except NoSuchExample:
        return {
            "verdict": "NO DIFFERENCE FOUND",
            "seed": seed,
            "inputs_tried": checks,
            "detail": f"No differing input among {checks} Hypothesis evaluations.",
        }
    except Exception as exc:
        return _not_tested(
            seed,
            f"comparison failed: {type(exc).__name__}: {exc}",
            inputs_tried=checks,
        )

    return {
        "verdict": "DIFFERENT",
        "seed": seed,
        "inputs_tried": checks,
        "smallest_differing_input": list(example),
        "old": run_function(
            old, function_name, copy.deepcopy(list(example)), observe_mutation=True
        ),
        "new": run_function(
            new, function_name, copy.deepcopy(list(example)), observe_mutation=True
        ),
    }


def _not_tested(seed: Any, reason: str, inputs_tried: int = 0) -> dict[str, Any]:
    return {
        "verdict": "NOT TESTED",
        "seed": seed,
        "inputs_tried": inputs_tried,
        "reason": reason,
    }


def _outcome_signature(result: dict[str, Any]) -> tuple[Any, ...]:
    status = result.get("status")
    if status == "value":
        return (
            "value",
            result.get("return_type"),
            _freeze(result.get("fingerprint")),
            result.get("stdout"),
            _freeze(result.get("input_after")),
        )
    if status == "exception":
        return (
            "exception",
            result.get("type"),
            re.sub(r"0x[0-9a-fA-F]+", "0x?", result.get("message", "")),
            result.get("stdout"),
            _freeze(result.get("input_after")),
        )
    return (status, result.get("type"), result.get("message"))


def _freeze(value: Any) -> Any:
    if isinstance(value, dict):
        return tuple(sorted((key, _freeze(item)) for key, item in value.items()))
    if isinstance(value, list):
        return tuple(_freeze(item) for item in value)
    return value


def _arguments_strategy(
    old: str,
    new: str,
    function_name: str,
    fixed_inputs: list[list[Any]],
):
    old_args = _function_parameters(old, function_name)
    new_args = _function_parameters(new, function_name)
    if len(old_args) != len(new_args):
        raise ValueError("old and new functions have different positional arity")

    strategies = []
    baseline = next((args for args in fixed_inputs if len(args) == len(old_args)), None)
    hints = []
    samples = []
    for index, (old_hint, new_hint) in enumerate(zip(old_args, new_args)):
        hint = old_hint or new_hint
        sample = baseline[index] if baseline is not None else None
        hints.append(hint)
        samples.append(sample)
        strategies.append(_strategy_for_hint(hint, sample))

    generated = st.tuples(*strategies)
    valid_fixed = [
        tuple(args)
        for args in fixed_inputs
        if len(args) == len(strategies)
        and all(_fixed_value_matches(value, hint, sample) for value, hint, sample in zip(args, hints, samples))
    ]
    if valid_fixed:
        return st.one_of(st.sampled_from(valid_fixed), generated)
    return generated


def _function_parameters(source: str, function_name: str) -> list[str | None]:
    tree = ast.parse(source)
    matches = [
        node for node in tree.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and node.name == function_name
    ]
    if len(matches) != 1:
        raise ValueError(f"expected one top-level function named {function_name!r}")
    function = matches[0]
    args = function.args
    if args.vararg or args.kwarg or args.kwonlyargs or args.posonlyargs:
        raise ValueError("only ordinary positional parameters are supported")
    positional = args.args
    defaults = len(args.defaults)
    required_count = len(positional) - defaults
    if required_count != len(positional):
        raise ValueError("functions with default parameters are not supported")
    return [ast.unparse(arg.annotation) if arg.annotation else None for arg in positional]


def _fixed_value_matches(value: Any, hint: str | None, sample: Any) -> bool:
    hint_tail = hint.split("[", 1)[0].rsplit(".", 1)[-1] if hint else None
    if hint_tail in {"int"}:
        return isinstance(value, int) and not isinstance(value, bool)
    if hint_tail in {"float"}:
        return isinstance(value, float)
    if hint_tail in {"str"}:
        return isinstance(value, str)
    if hint_tail in {"bool"}:
        return isinstance(value, bool)
    if hint_tail in {"list", "List"}:
        return isinstance(value, list)
    if hint is None and isinstance(sample, list):
        if not isinstance(value, list):
            return False
        if sample:
            return all(type(item) is type(sample[0]) for item in value)
        return True
    if hint_tail in {"dict", "Dict"}:
        return isinstance(value, dict)
    return sample is None or type(value) is type(sample)


def _strategy_for_hint(hint: str | None, sample: Any):
    hint_tail = hint.split("[", 1)[0].rsplit(".", 1)[-1] if hint else None
    if hint and "|" in hint:
        return st.one_of(*[_strategy_for_hint(part.strip(), sample) for part in hint.split("|")])
    if hint and hint.startswith("Optional[") and hint.endswith("]"):
        return st.one_of(st.none(), _strategy_for_hint(hint[9:-1], sample))
    if hint_tail in {"int"} or (hint is None and isinstance(sample, int) and not isinstance(sample, bool)):
        return st.integers(min_value=-10**30, max_value=10**30)
    if hint_tail in {"float"} or (hint is None and isinstance(sample, float)):
        return st.floats(allow_nan=False, allow_infinity=False, width=64)
    if hint_tail in {"str"} or (hint is None and isinstance(sample, str)):
        return st.text(max_size=20)
    if hint_tail in {"bool"} or (hint is None and isinstance(sample, bool)):
        return st.booleans()
    if hint_tail in {"list", "List"} or (hint is None and isinstance(sample, list)):
        element_hint = None
        if hint and "[" in hint and "]" in hint:
            element_hint = hint[hint.find("[") + 1:hint.rfind("]")].split(",", 1)[0].strip()
        if element_hint:
            element_strategy = _strategy_for_hint(element_hint, None)
        elif isinstance(sample, list) and sample:
            first_type = type(sample[0])
            if first_type is int:
                element_strategy = st.integers(min_value=-10**30, max_value=10**30)
            elif first_type is float:
                element_strategy = st.floats(allow_nan=False, allow_infinity=False, width=64)
            elif first_type is str:
                element_strategy = st.text(max_size=10)
            elif first_type is bool:
                element_strategy = st.booleans()
            elif first_type is list:
                element_strategy = st.lists(st.integers(-10, 10), max_size=5)
            else:
                element_strategy = st.just(sample[0])
        else:
            element_strategy = st.one_of(st.integers(-10, 10), st.text(max_size=5))
        return st.lists(element_strategy, max_size=8)
    if hint_tail in {"dict", "Dict"} or (hint is None and isinstance(sample, dict)):
        key_hint, value_hint = None, None
        if hint and "[" in hint and "]" in hint:
            parts = hint[hint.find("[") + 1:hint.rfind("]")].split(",", 1)
            if len(parts) == 2:
                key_hint, value_hint = parts[0].strip(), parts[1].strip()
        key_strategy = _strategy_for_hint(key_hint, None) if key_hint else st.text(max_size=5)
        value_strategy = _strategy_for_hint(value_hint, None) if value_hint else st.integers(-10, 10)
        return st.dictionaries(key_strategy, value_strategy, max_size=5)
    return st.one_of(
        st.none(),
        st.booleans(),
        st.integers(-20, 20),
        st.floats(allow_nan=False, allow_infinity=False, width=64),
        st.text(max_size=10),
        st.lists(st.integers(-5, 5), max_size=5),
    )

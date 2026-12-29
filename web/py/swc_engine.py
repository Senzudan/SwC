"""Dependency-free behavioural comparison engine for See What Changes.

This module is the Pyodide-side port of ``src/swc/compare.py``. It keeps the
same verdict vocabulary (``DIFFERENT`` / ``NO DIFFERENCE FOUND`` /
``NOT TESTED``), the same result keys, the same argument-derivation rules and
the same outcome signatures (type fingerprint, stdout, post-call arguments and
exception text), so evidence produced here can be compared against the
Docker-backed implementation case by case.

Two things are deliberately different, and both are reported to the caller
rather than hidden:

1. Input generation. Hypothesis is not available in the browser, so candidates
   come from a deterministic, seeded generator with an explicit edge-value
   battery. ``inputs_tried`` is therefore not comparable with Hypothesis run
   counts, only the verdicts and the observed evidence are.
2. Timeouts. Nothing inside CPython can preempt ``while True: pass``. The page
   terminates the whole Web Worker on a wall-clock limit; this module only
   checks a cooperative budget between candidate inputs.

Standard library only: ``ast``, ``contextlib``, ``io``, ``itertools``, ``json``,
``math``, ``platform``, ``random``, ``re``, ``sys``, ``time``.
"""

from __future__ import annotations

import ast
import builtins
import contextlib
import io
import itertools
import json
import math
import platform
import random
import re
import sys
import time
from typing import Any

DEFAULT_MAX_EXAMPLES = 20
MAX_REPORTED_INPUTS = 500
_INT_BOUND = 10**30
_STRING_MAX = 20
_LIST_MAX = 8
_DICT_MAX = 5
_STDOUT_LIMIT = 2000
_MAX_SHRINK_STEPS = 120
_PYODIDE_MODULE_PREFIXES = (
    "socket", "ssl", "http", "urllib", "ftplib", "smtplib", "imaplib",
    "poplib", "nntplib", "telnetlib", "xmlrpc", "webbrowser", "requests",
    "subprocess", "multiprocessing", "ctypes", "pyodide.http", "pyodide.fetch",
)


# ---------------------------------------------------------------------------
# Public entry points


def compare(
    old: str,
    new: str,
    function_name: str,
    *,
    seed: int = 0,
    max_examples: int = DEFAULT_MAX_EXAMPLES,
    fixed_inputs: list[list[Any]] | None = None,
    budget_ms: int | None = None,
) -> dict[str, Any]:
    """Compare two source snippets. Inputs are positional argument lists.

    Mirrors ``swc.compare.compare``: annotations are read statically, both
    versions are executed for every candidate input, and the first observed
    difference is shrunk before it is reported.
    """
    if not isinstance(seed, int) or isinstance(seed, bool):
        return _not_tested(seed, "seed must be an integer")
    if not isinstance(max_examples, int) or max_examples <= 0:
        return _not_tested(seed, "max_examples must be positive")
    fixed_inputs = fixed_inputs or []
    try:
        parameter_hints = _function_parameters(old, function_name)
        new_hints = _function_parameters(new, function_name)
        if len(parameter_hints) != len(new_hints):
            raise ValueError("old and new functions have different positional arity")
        hints = [left or right for left, right in zip(parameter_hints, new_hints)]
        baseline = next(
            (args for args in fixed_inputs if len(args) == len(hints)), None
        )
        samples = [
            baseline[index] if baseline is not None else None
            for index in range(len(hints))
        ]
    except (SyntaxError, ValueError, TypeError) as exc:
        return _not_tested(
            seed, f"could not derive input strategies: {type(exc).__name__}: {exc}"
        )

    started = time.monotonic()
    deadline = started + budget_ms / 1000.0 if budget_ms else None
    rng = random.Random(seed)
    budget = max(max_examples, len(fixed_inputs) * 3)
    candidates = _candidates(hints, samples, fixed_inputs, rng, budget * 4)
    search_evaluations = 0
    tested: list[list[Any]] = []
    shrink_evaluations = 0

    def differs(args: list[Any]) -> bool:
        nonlocal search_evaluations
        search_evaluations += 1
        old_result = evaluate(old, function_name, list(args), observe_mutation=True)
        new_result = evaluate(new, function_name, list(args), observe_mutation=True)
        for side, result in (("old", old_result), ("new", new_result)):
            if result.get("status") == "timeout":
                raise RuntimeError(f"{side} version timed out in the sandbox")
            if result.get("type") in {"ContainerError", "ImportError", "ModuleNotFoundError"}:
                raise RuntimeError(
                    f"{side} version is unsupported in the sandbox: "
                    f"{result.get('type')}: {result.get('message', '')}"
                )
            if result.get("status") not in {"value", "exception"}:
                raise RuntimeError(f"{side} sandbox execution unavailable: {result}")
        return _outcome_signature(old_result) != _outcome_signature(new_result)

    differing: list[Any] | None = None
    for candidate in candidates:
        if search_evaluations >= budget:
            break
        if deadline is not None and time.monotonic() > deadline:
            return _not_tested(
                seed,
                "comparison exceeded the run budget before a verdict was reached",
                inputs_tried=search_evaluations,
                tested=tested,
            )
        tested.append(candidate)
        try:
            if differs(candidate):
                differing = candidate
                break
        except RuntimeError as exc:
            return _not_tested(
                seed, f"comparison failed: {type(exc).__name__}: {exc}",
                inputs_tried=search_evaluations, tested=tested,
            )

    if differing is None:
        return {
            "verdict": "NO DIFFERENCE FOUND",
            "seed": seed,
            "inputs_tried": search_evaluations,
            "evaluations": search_evaluations,
            "detail": f"No differing input among {search_evaluations} candidate inputs.",
            "tested_inputs": tested[:MAX_REPORTED_INPUTS],
            "strategy": _strategy_summary(hints, samples),
            "display": {
                "tested_inputs": [
                    _call_repr(function_name, args) for args in tested[:MAX_REPORTED_INPUTS]
                ],
            },
        }

    try:
        smallest, shrink_evaluations = _shrink(differing, differs, hints)
    except RuntimeError as exc:
        return _not_tested(
            seed, f"comparison failed: {type(exc).__name__}: {exc}",
            inputs_tried=search_evaluations, tested=tested,
        )

    old_result = evaluate(old, function_name, list(smallest), observe_mutation=True)
    new_result = evaluate(new, function_name, list(smallest), observe_mutation=True)
    return {
        "verdict": "DIFFERENT",
        "seed": seed,
        "inputs_tried": search_evaluations,
        "evaluations": search_evaluations + shrink_evaluations + 2,
        "smallest_differing_input": list(smallest),
        "smallest_is_literal_input": True,
        "old": old_result,
        "new": new_result,
        "tested_inputs": tested[:MAX_REPORTED_INPUTS],
        "strategy": _strategy_summary(hints, samples),
        "display": {
            "input": _call_repr(function_name, smallest),
            "old": _outcome_display(old_result),
            "new": _outcome_display(new_result),
        },
    }


def compare_json(request_json: str) -> str:
    """Entry point used by the page. Takes and returns JSON text."""
    request = json.loads(request_json)
    started = time.monotonic()
    result = compare(
        request["old"],
        request["new"],
        request["function_name"],
        seed=request.get("seed", 0),
        max_examples=request.get("max_examples", DEFAULT_MAX_EXAMPLES),
        fixed_inputs=request.get("fixed_inputs") or [],
        budget_ms=request.get("budget_ms"),
    )
    result["runtime"] = runtime_info()
    result["engine"] = "swc_engine"
    result["elapsed_ms"] = int((time.monotonic() - started) * 1000)
    return json.dumps(result, ensure_ascii=False)


def runtime_info() -> dict[str, Any]:
    return {
        "python": platform.python_version(),
        "implementation": platform.python_implementation(),
        "pyodide": hasattr(sys, "_emscripten_info"),
        "platform": sys.platform,
    }


# ---------------------------------------------------------------------------
# Execution. Mirrors the container program in src/swc/runner.py exactly, so the
# same input yields the same evidence dict on either side of the port.


def evaluate(
    source: str,
    function_name: str,
    args: list[Any],
    *,
    observe_mutation: bool = False,
) -> dict[str, Any]:
    """Run ``source``'s function with positional ``args`` and describe the outcome."""
    args = json.loads(json.dumps(args))
    before = json.loads(json.dumps(args))
    printed = io.StringIO()
    snapshot = _InterpreterSnapshot()
    try:
        try:
            with contextlib.redirect_stdout(printed), contextlib.redirect_stderr(io.StringIO()):
                namespace: dict[str, Any] = {"__name__": "__sandbox__"}
                exec(compile(source, "<submitted-function>", "exec"), namespace)
                function = namespace[function_name]
                value = function(*args)
            try:
                fingerprint = _tag(value)
                try:
                    json.dumps(value)
                    shown = value
                except (TypeError, ValueError):
                    shown = repr(value)
                result: dict[str, Any] = {
                    "status": "value",
                    "value": shown,
                    "value_repr": _safe_repr(value),
                    "fingerprint": fingerprint,
                }
            except ValueError as exc:
                result = {"status": "unsupported", "message": str(exc)}
            if observe_mutation:
                result.update({
                    "return_type": type(value).__name__,
                    "input_after": args,
                    "mutated": args != before,
                })
            result["stdout"] = printed.getvalue()[:_STDOUT_LIMIT]
            return result
        except BaseException as exc:  # noqa: BLE001 - mirrors the sandbox program
            result = {
                "status": "exception",
                "type": type(exc).__name__,
                "message": str(exc),
                "stdout": printed.getvalue()[:_STDOUT_LIMIT],
            }
            if observe_mutation:
                result.update({"input_after": args, "mutated": args != before})
            return result
    finally:
        snapshot.restore()


def _tag(value: Any) -> Any:
    """Type-preserving form of a value, so set/tuple/list and 1/True stay distinct."""
    kind = type(value).__name__
    if value is None or type(value) in (bool, int, str):
        return [kind, value]
    if type(value) is float:
        return [kind, repr(value)]
    if type(value) in (list, tuple):
        return [kind, [_tag(item) for item in value]]
    if type(value) in (set, frozenset):
        return [kind, sorted(json.dumps(_tag(item)) for item in value)]
    if type(value) is dict:
        return [kind, sorted([json.dumps(_tag(key)), _tag(item)] for key, item in value.items())]
    raise ValueError("unsupported value type: " + kind)


def signature(result: dict[str, Any]) -> Any:
    """Public alias of the outcome signature used to decide DIFFERENT."""
    return _outcome_signature(result)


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


class _InterpreterSnapshot:
    """Undo interpreter-level side effects between candidate inputs.

    The Docker runner starts a fresh process per evaluation. Pyodide cannot, so
    each evaluation restores the interpreter state it could observe: modules,
    builtins, ``sys.path`` and the recursion limit.
    """

    def __init__(self) -> None:
        self.modules = set(sys.modules)
        self.builtins = dict(builtins.__dict__)
        self.path = list(sys.path)
        self.recursion = sys.getrecursionlimit()

    def restore(self) -> None:
        for name in set(sys.modules) - self.modules:
            sys.modules.pop(name, None)
        for name in self.builtins:
            if name not in builtins.__dict__:
                builtins.__dict__[name] = self.builtins[name]
        for name in list(builtins.__dict__):
            if name not in self.builtins:
                del builtins.__dict__[name]
        sys.path[:] = self.path
        sys.setrecursionlimit(self.recursion)


# ---------------------------------------------------------------------------
# Argument derivation. Same rules as compare.py, deterministic generator.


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


def _hint_kind(hint: str | None) -> str | None:
    if not hint:
        return None
    return hint.split("[", 1)[0].rsplit(".", 1)[-1]


def _union_parts(hint: str) -> list[str] | None:
    if "|" in hint:
        return [part.strip() for part in hint.split("|")]
    if hint.startswith("Optional[") and hint.endswith("]"):
        return ["None", hint[9:-1]]
    if hint.startswith("Union[") and hint.endswith("]"):
        return [part.strip() for part in hint[6:-1].split(",")]
    return None


def _fixed_value_matches(value: Any, hint: str | None, sample: Any) -> bool:
    kind = _hint_kind(hint)
    if kind in {"int"}:
        return isinstance(value, int) and not isinstance(value, bool)
    if kind in {"float"}:
        return isinstance(value, float)
    if kind in {"str"}:
        return isinstance(value, str)
    if kind in {"bool"}:
        return isinstance(value, bool)
    if kind in {"list", "List"}:
        return isinstance(value, list)
    if hint is None and isinstance(sample, list):
        if not isinstance(value, list):
            return False
        if sample:
            return all(type(item) is type(sample[0]) for item in value)
        return True
    if kind in {"dict", "Dict"}:
        return isinstance(value, dict)
    return sample is None or type(value) is type(sample)


def _edge_values(hint: str | None, sample: Any) -> list[Any]:
    union = _union_parts(hint) if hint else None
    if union:
        edges: list[Any] = []
        for part in union:
            if part == "None":
                edges.append(None)
            else:
                edges.extend(_edge_values(part, sample))
        return _dedupe(edges)

    kind = _hint_kind(hint)
    if kind == "int" or (hint is None and _is_int(sample)):
        return [0, 1, -1, 2, -2, 10, 255, 256, 1000, 2**60 + 1, _INT_BOUND, -_INT_BOUND]
    if kind == "float" or (hint is None and isinstance(sample, float)):
        return [0.0, 1.0, -1.0, 0.5, 1.5, -2.5, 1.25, 1.236, 0.1 + 0.2, 1e16, 1e-8, 2.675]
    if kind == "str" or (hint is None and isinstance(sample, str)):
        return ["", "a", "A", "  ", "abc", "é", "ß", "Straße", "café", "🙂", "a" * _STRING_MAX]
    if kind == "bool" or (hint is None and isinstance(sample, bool)):
        return [False, True]
    if kind in {"list", "List"} or (hint is None and isinstance(sample, list)):
        element_hint = _element_hint(hint) or _sample_element_kind(sample)
        element_edges = _edge_values(element_hint, None) if element_hint else [0, 1, "a"]
        element_edges = element_edges[:4]
        base = [0, 1, 2]
        return [
            [], [0], [1], [1, 1], [1, 2], [3, 1, 3], [-1, 0, 1], [2, 1, 2],
            [base[index % len(base)] for index in range(_LIST_MAX)],
            [element_edges[0], element_edges[-1]],
            [element_edges[0]] * 2,
        ]
    if kind in {"dict", "Dict"} or (hint is None and isinstance(sample, dict)):
        key_hint, value_hint = _dict_hints(hint)
        key_edges = [value for value in (
            _edge_values(key_hint, None) if key_hint else ["a", "b"]
        ) if _is_hashable(value)] or ["a"]
        value_edges = _edge_values(value_hint, None) if value_hint else [0, 1]
        return [
            {},
            {key_edges[0]: value_edges[0]},
            {key_edges[0]: value_edges[0], key_edges[-1]: value_edges[-1]},
            {key_edges[1 % len(key_edges)]: value_edges[0]},
        ]
    return [None, False, True, 0, 1, -1, 0.0, 1.5, "", "a", [], [0], {}]


def _random_value(hint: str | None, sample: Any, rng: random.Random) -> Any:
    union = _union_parts(hint) if hint else None
    if union:
        return _random_value(rng.choice(union), sample, rng)

    kind = _hint_kind(hint)
    if kind == "int" or (hint is None and _is_int(sample)):
        return rng.randint(-_INT_BOUND, _INT_BOUND)
    if kind == "float" or (hint is None and isinstance(sample, float)):
        raw = rng.choice([
            rng.uniform(-1e3, 1e3),
            rng.uniform(-1e12, 1e12),
            float(rng.randint(-10**6, 10**6)),
        ])
        return raw if math.isfinite(raw) else 0.0
    if kind == "str" or (hint is None and isinstance(sample, str)):
        alphabet = "abcdefghij ABC0123éß🙂-\n\t"
        length = rng.randint(0, _STRING_MAX)
        return "".join(rng.choice(alphabet) for _ in range(length))
    if kind == "bool" or (hint is None and isinstance(sample, bool)):
        return rng.choice([True, False])
    if kind in {"list", "List"} or (hint is None and isinstance(sample, list)):
        element_hint = _element_hint(hint) or _sample_element_kind(sample)
        return [
            _random_value(element_hint, None, rng)
            for _ in range(rng.randint(0, _LIST_MAX))
        ]
    if kind in {"dict", "Dict"} or (hint is None and isinstance(sample, dict)):
        key_hint, value_hint = _dict_hints(hint)
        keys = _hashable_keys(key_hint, rng)
        return {
            rng.choice(keys): _random_value(value_hint, None, rng)
            for _ in range(rng.randint(0, _DICT_MAX))
        }
    return rng.choice([None, False, True, 0, 3, -7, 1.5, "", "abc", [1, 2], []])


def _hashable_keys(key_hint: str | None, rng: random.Random) -> list[Any]:
    """Dictionary keys must be hashable, whatever the hint says."""
    candidates = _edge_values(key_hint, None) if key_hint else ["a", "b", ""]
    candidates = [value for value in candidates if _is_hashable(value)]
    if key_hint:
        candidates.extend(
            value for value in (_random_value(key_hint, None, rng) for _ in range(3))
            if _is_hashable(value)
        )
    return candidates or ["a"]


def _is_hashable(value: Any) -> bool:
    try:
        hash(value)
    except TypeError:
        return False
    return True


def _sample_element_kind(sample: Any) -> str | None:
    """Mirror compare.py: an unannotated list is typed from its first element."""
    if not isinstance(sample, list) or not sample:
        return None
    kind = type(sample[0]).__name__
    return kind if kind in {"int", "float", "str", "bool", "list", "dict"} else None


def _element_hint(hint: str | None) -> str | None:
    if hint and "[" in hint and "]" in hint:
        return hint[hint.find("[") + 1:hint.rfind("]")].split(",", 1)[0].strip()
    return None


def _dict_hints(hint: str | None) -> tuple[str | None, str | None]:
    if hint and "[" in hint and "]" in hint:
        parts = hint[hint.find("[") + 1:hint.rfind("]")].split(",", 1)
        if len(parts) == 2:
            return parts[0].strip(), parts[1].strip()
    return None, None


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _dedupe(values: list[Any]) -> list[Any]:
    seen: set[str] = set()
    unique: list[Any] = []
    for value in values:
        key = json.dumps(value, sort_keys=True, default=repr)
        if key in seen:
            continue
        seen.add(key)
        unique.append(value)
    return unique


def _candidates(
    hints: list[str | None],
    samples: list[Any],
    fixed_inputs: list[list[Any]],
    rng: random.Random,
    limit: int,
) -> list[list[Any]]:
    ordered: list[list[Any]] = []
    seen: set[str] = set()

    def add(args: list[Any]) -> None:
        key = json.dumps(args, sort_keys=True, ensure_ascii=False, default=repr)
        if key in seen:
            return
        seen.add(key)
        ordered.append(list(args))

    for args in fixed_inputs:
        if len(args) == len(hints) and all(
            _fixed_value_matches(value, hint, sample)
            for value, hint, sample in zip(args, hints, samples)
        ):
            add(args)

    if not hints:
        add([])
        return ordered

    edge_lists = [_edge_values(hint, sample) for hint, sample in zip(hints, samples)]
    width = max(len(edges) for edges in edge_lists)
    for index in range(width):
        add([edges[index % len(edges)] for edges in edge_lists])
    for combo in itertools.islice(itertools.product(*[edges[:3] for edges in edge_lists]), 48):
        add(list(combo))
    guard = 0
    while len(ordered) < limit and guard < limit * 4:
        guard += 1
        add([_random_value(hint, sample, rng) for hint, sample in zip(hints, samples)])
    return ordered


def _shrink(args: list[Any], differs, hints: list[str | None]) -> tuple[list[Any], int]:
    """Greedy local shrink: prefer smaller inputs that keep the difference visible."""
    current = list(args)
    evaluations = 0
    steps = 0
    improved = True
    while improved and steps < _MAX_SHRINK_STEPS:
        improved = False
        for index in range(len(current)):
            for replacement in _simplifications(current[index], hints[index] if index < len(hints) else None):
                steps += 1
                if steps >= _MAX_SHRINK_STEPS:
                    break
                candidate = list(current)
                candidate[index] = replacement
                evaluations += 1
                try:
                    still_differs = differs(candidate)
                except RuntimeError:
                    continue
                if still_differs and _smallness(candidate) < _smallness(current):
                    current = candidate
                    improved = True
                    break
            if steps >= _MAX_SHRINK_STEPS:
                break
    return current, evaluations


def _simplifications(value: Any, hint: str | None) -> list[Any]:
    kind = _hint_kind(hint) or type(value).__name__
    options: list[Any] = []
    if kind in {"int"}:
        options = [0, 1, -1, value // 2 if isinstance(value, int) else 0]
    elif kind in {"float"}:
        options = [0.0, 1.0, -1.0, value / 2 if isinstance(value, float) else 0.0]
    elif kind in {"str"}:
        if isinstance(value, str):
            options = ["", value[: len(value) // 2], value[:1], value.strip()]
    elif kind in {"bool"}:
        options = [False, True]
    elif kind in {"list", "List"}:
        if isinstance(value, list):
            options = [[], value[: len(value) // 2], value[:1], value[1:]]
            options.extend([0] * len(value))
    elif kind in {"dict", "Dict"}:
        if isinstance(value, dict):
            options = [{}, dict(list(value.items())[:1])]
    else:
        if isinstance(value, (list, tuple)):
            options = [[], value[:1]]
        elif isinstance(value, str):
            options = ["", value[:1]]
        elif _is_int(value):
            options = [0, 1]
        elif isinstance(value, float):
            options = [0.0, 1.0]
        elif value is None:
            options = [None]
        else:
            options = [None, 0, ""]
    return [
        option for option in _dedupe(options)
        if type(option) is type(value) or (option is None and value is not None)
    ][:4]


def _safe_repr(value: Any) -> str:
    try:
        return repr(value)[:_STDOUT_LIMIT]
    except BaseException:  # noqa: BLE001 - a broken __repr__ must not hide a result
        return "<unreprable value>"


def _call_repr(function_name: str, args: list[Any]) -> str:
    return f"{function_name}({', '.join(repr(value) for value in args)})"


def _outcome_display(result: dict[str, Any]) -> str:
    status = result.get("status")
    if status == "value":
        shown = result.get("value_repr")
        lines = [f"returned {shown}" if shown is not None else f"returned {result.get('value')!r}"]
        if result.get("return_type"):
            lines.append(f"type: {result['return_type']}")
        if result.get("mutated"):
            lines.append("arguments were modified in place")
        if result.get("stdout"):
            lines.append(f"stdout: {result['stdout']!r}")
        return "\n".join(lines)
    if status == "exception":
        lines = [f"raised {result.get('type')}: {result.get('message')}"]
        if result.get("mutated"):
            lines.append("arguments were modified in place")
        if result.get("stdout"):
            lines.append(f"stdout: {result['stdout']!r}")
        return "\n".join(lines)
    return f"{status}: {result.get('message', '')}"


def _smallness(args: list[Any]) -> tuple[int, int, str]:
    encoded = json.dumps(args, ensure_ascii=False, default=repr)
    return (len(encoded), len(args), encoded)


def _strategy_summary(hints: list[str | None], samples: list[Any] | None = None) -> list[dict[str, Any]]:
    summary = []
    samples = samples or [None] * len(hints)
    for index, hint in enumerate(hints):
        sample = samples[index] if index < len(samples) else None
        kind = _hint_kind(hint) or ("unannotated, typed from your input" if sample is not None else "unannotated")
        edges = _edge_values(hint, sample)
        shown = ", ".join(_short(value) for value in edges[:6])
        summary.append({
            "position": index,
            "annotation": hint,
            "kind": kind,
            "edge_values": [json.loads(json.dumps(value, default=repr)) for value in edges],
            "description": f"{kind}: {shown}, plus seeded random values",
        })
    return summary


def _short(value: Any) -> str:
    text = json.dumps(value, ensure_ascii=False, default=repr)
    return text if len(text) <= 12 else text[:11] + "…"


def _not_tested(
    seed: Any,
    reason: str,
    inputs_tried: int = 0,
    tested: list[list[Any]] | None = None,
) -> dict[str, Any]:
    return {
        "verdict": "NOT TESTED",
        "seed": seed,
        "inputs_tried": inputs_tried,
        "reason": reason,
        "tested_inputs": (tested or [])[:MAX_REPORTED_INPUTS],
    }

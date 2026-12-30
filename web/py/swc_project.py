"""Impact analysis for a small multi-file Python project.

Two independent answers, kept visibly separate:

* **Static (``ast``)**: which functions changed, which functions can reach them
  through call sites the analyser can resolve, and where resolution stops.
  Every file gets one of:

    - ``CHANGED``    — it defines a function whose source (or module-level code) changed
    - ``LINKED``     — a fully resolved call path from this file reaches a changed function
    - ``UNKNOWN``    — a call path leads into something that cannot be resolved
                       (``getattr`` dispatch, dispatch tables, callbacks, computed calls)
    - ``NO CALL PATH`` — every call was resolved and none reaches a change

* **Observed (runtime)**: for each prepared input the entry point is executed
  against the old and the new project with ``sys.settrace`` recording every call,
  return and exception of every function in every file. A file is ``CHANGED`` if
  any of those records differ, ``SAME`` if it was entered and they never did, and
  ``NOT EXERCISED`` if no run entered it.

``NO CALL PATH`` describes the call sites the analyser could resolve. It is not a
claim that the file is unaffected: a file with no call path to the change can still
be observed to change, because its arguments moved.

Static reachability is a claim about call sites. Observation is a claim about the
inputs that were tried. Neither is a claim of complete coverage, and the two
disagree on purpose: a file can be ``LINKED`` and observed ``SAME``, and a file
with no call path to the change can be observed ``CHANGED`` because its arguments
moved.
"""

from __future__ import annotations

import ast
import json
import re
import sys
import time
import types
from typing import Any

PROJECT_PREFIX = "<swc-project>:"
MAX_EVENTS_PER_MODULE = 300
MAX_REPORTED_PATHS = 3
MAX_PATHS_SCANNED = 200
# "NO CALL PATH", not "UNAFFECTED": the label reports what the analyser could see,
# and the absence of a call path is not evidence that a file is unaffected.
STATIC_LABELS = ("CHANGED", "LINKED", "UNKNOWN", "NO CALL PATH")
# Prepared claims are keyed by slug, so a label with spaces keeps a stable key.
STATIC_SLUGS = {
    "CHANGED": "changed",
    "LINKED": "linked",
    "UNKNOWN": "unknown",
    "NO CALL PATH": "no_call_path",
}
OBSERVED_LABELS = ("CHANGED", "SAME", "NOT EXERCISED")

_DYNAMIC_BUILTINS = {
    "getattr", "setattr", "delattr", "eval", "exec", "globals", "locals",
    "vars", "__import__", "compile", "breakpoint",
}

LIMITS = [
    "Only these three prepared projects and their prepared inputs were examined.",
    "Static reachability follows resolved call sites only. Dynamic dispatch, "
    "callbacks, getattr, dispatch tables, decorators, monkeypatching, importlib "
    "and generated code are left unresolved and reported as UNKNOWN, never as "
    "NO CALL PATH.",
    "NO CALL PATH means no resolved call site reaches the change. It does not mean "
    "the file is unaffected: a file with no call path can still behave differently "
    "because its arguments moved.",
    "LINKED means a call path exists in the source. It does not mean the behaviour "
    "changes; one linked file below is observed unchanged.",
    "Method calls on values whose type the analyser does not know (value.strip(), "
    "table.get(key)) are counted as opaque and treated as outside the project.",
    "Observed means these inputs produced these records. A different input can "
    "produce a different answer, and an unexercised file says nothing at all.",
    "This is not complete impact coverage and must not be presented as such.",
]


# ---------------------------------------------------------------------------
# Static analysis


class _Model:
    """Parsed project: definitions, imports and resolved call edges."""

    def __init__(self, files: dict[str, str]) -> None:
        self.files = files
        self.defined: dict[str, ast.AST] = {}
        self.module_of: dict[str, str] = {}
        self.class_of: dict[str, str | None] = {}
        self.params: dict[str, set[str]] = {}
        self.locals: dict[str, set[str]] = {}
        self.imports: dict[str, dict[str, tuple[str, ...]]] = {}
        self.classes: dict[str, set[str]] = {}
        self.edges: dict[str, list[dict[str, Any]]] = {}
        self.module_level: dict[str, list[ast.stmt]] = {}
        for module, source in files.items():
            self._load(module, source)
        for qualname, node in self.defined.items():
            self.edges[qualname] = self._edges_for(node, self.module_of[qualname], qualname)

    # -- parsing ----------------------------------------------------------

    def _load(self, module: str, source: str) -> None:
        try:
            tree = ast.parse(source, filename=f"{PROJECT_PREFIX}{module}.py")
        except SyntaxError as exc:
            raise ValueError(f"{module}.py does not parse: line {exc.lineno}: {exc.msg}") from exc
        self.imports[module] = {}
        self.classes[module] = set()
        self.module_level[module] = []
        for node in tree.body:
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                self._record_import(module, node)
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                self._define(module, node.name, node, None)
                self.module_level[module].append(node)
            elif isinstance(node, ast.ClassDef):
                self.classes[module].add(node.name)
                for item in node.body:
                    if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        self._define(module, f"{node.name}.{item.name}", item, node.name)
                self.module_level[module].append(node)
            else:
                self.module_level[module].append(node)

    def _define(self, module: str, qualname: str, node: ast.AST, class_name: str | None) -> None:
        full = f"{module}.{qualname}"
        self.defined[full] = node
        self.module_of[full] = module
        self.class_of[full] = class_name
        args = node.args
        names = {arg.arg for arg in (*args.posonlyargs, *args.args, *args.kwonlyargs)}
        if args.vararg:
            names.add(args.vararg.arg)
        if args.kwarg:
            names.add(args.kwarg.arg)
        self.params[full] = names
        self.locals[full] = {
            child.id for child in ast.walk(node)
            if isinstance(child, ast.Name) and isinstance(child.ctx, ast.Store)
        }

    def _record_import(self, module: str, node: ast.stmt) -> None:
        if isinstance(node, ast.Import):
            for alias in node.names:
                local = alias.asname or alias.name.split(".", 1)[0]
                self.imports[module][local] = ("module", alias.name)
            return
        if node.level:
            self.imports[module][f"<relative:{ast.unparse(node)}>"] = ("relative",)
            return
        for alias in node.names:
            if alias.name == "*":
                self.imports[module]["<star>"] = ("star", node.module or "")
                continue
            local = alias.asname or alias.name
            self.imports[module][local] = ("symbol", node.module or "", alias.name)

    # -- call edges -------------------------------------------------------

    def _edges_for(self, node: ast.AST, module: str, qualname: str) -> list[dict[str, Any]]:
        edges: list[dict[str, Any]] = []
        for child in ast.walk(node):
            if not isinstance(child, ast.Call):
                continue
            kind, target, reason = self._resolve(child.func, module, qualname)
            edges.append({
                "kind": kind, "target": target, "line": getattr(child, "lineno", 0),
                "expression": _short_source(child.func), "reason": reason,
            })
            for argument in (*child.args, *[keyword.value for keyword in child.keywords]):
                if isinstance(argument, ast.Name):
                    ref_kind, ref_target, _ = self._resolve(argument, module, qualname)
                    if ref_kind == "project":
                        # A project function passed as a value: we know it is
                        # involved, not when or whether the callee will run it.
                        edges.append({
                            "kind": "unknown", "target": ref_target,
                            "line": getattr(child, "lineno", 0),
                            "expression": _short_source(child),
                            "reason": "project function passed as a callback",
                        })
        return edges

    def _resolve(self, expr: ast.expr, module: str, qualname: str) -> tuple[str, str | None, str]:
        if isinstance(expr, ast.Name):
            return self._resolve_name(expr.id, module, qualname)
        if isinstance(expr, ast.Attribute):
            return self._resolve_attribute(expr, module, qualname)
        if isinstance(expr, ast.Subscript):
            return ("unknown", None, "call through a container (dispatch table)")
        if isinstance(expr, ast.Lambda):
            return ("unknown", None, "call of an inline function")
        if isinstance(expr, ast.Call):
            return ("unknown", None, "call of a value returned by another call")
        if isinstance(expr, ast.IfExp):
            return ("unknown", None, "call of a conditional expression")
        return ("unknown", None, f"call of a {type(expr).__name__}")

    def _resolve_name(self, name: str, module: str, qualname: str) -> tuple[str, str | None, str]:
        if name in _DYNAMIC_BUILTINS:
            return ("unknown", None, f"dynamic lookup via {name}()")
        local = f"{module}.{name}"
        if local in self.defined:
            return ("project", local, "")
        imports = self.imports.get(module, {})
        if name in imports:
            entry = imports[name]
            if entry[0] == "symbol":
                _, source_module, source_name = entry
                if source_module in self.files:
                    target = f"{source_module}.{source_name}"
                    if target in self.defined:
                        return ("project", target, "")
                    return ("unknown", None,
                            f"imported {source_name!r} is not a function in {source_module}")
                return ("external", None, "")
            if entry[0] == "module":
                return ("unknown", None, "module object called directly")
            return ("unknown", None, "import form the analyser does not follow")
        if name in self.params.get(qualname, set()):
            return ("unknown", None, "call of a parameter supplied at runtime")
        if name in self.locals.get(qualname, set()):
            return ("unknown", None, "call of a local variable assigned at runtime")
        if hasattr(__import__("builtins"), name):
            return ("external", None, "")
        return ("unknown", None, f"name {name!r} is not defined in {module}")

    def _resolve_attribute(self, expr: ast.Attribute, module: str, qualname: str) -> tuple[str, str | None, str]:
        base = expr.value
        if not isinstance(base, ast.Name):
            return ("opaque", None, "method of a value the analyser cannot type")
        imports = self.imports.get(module, {})
        entry = imports.get(base.id)
        if entry and entry[0] == "module":
            target_module = entry[1]
            if target_module in self.files:
                candidate = f"{target_module}.{expr.attr}"
                if candidate in self.defined:
                    return ("project", candidate, "")
                return ("unknown", None,
                        f"{target_module}.{expr.attr} is not a function in this project")
            return ("external", None, "")
        if entry and entry[0] == "symbol" and entry[1] in self.files:
            candidate = f"{entry[1]}.{entry[2]}.{expr.attr}"
            if candidate in self.defined:
                return ("project", candidate, "")
            return ("unknown", None, f"attribute of imported {entry[2]!r}")
        if base.id in self.classes.get(module, set()):
            candidate = f"{module}.{base.id}.{expr.attr}"
            if candidate in self.defined:
                return ("project", candidate, "")
            return ("unknown", None, f"{base.id}.{expr.attr} is not a method in this project")
        if base.id == "self":
            class_name = self.class_of.get(qualname)
            if class_name:
                candidate = f"{module}.{class_name}.{expr.attr}"
                if candidate in self.defined:
                    return ("project", candidate, "")
            return ("unknown", None, "self attribute not defined in this project")
        return ("opaque", None, f"method of {base.id!r}, whose type the analyser does not know")

    # -- reachability -----------------------------------------------------

    def changed_functions(self, other: "_Model") -> dict[str, str]:
        changed: dict[str, str] = {}
        for qualname in set(self.defined) | set(other.defined):
            if qualname not in self.defined:
                changed[qualname] = "added"
            elif qualname not in other.defined:
                changed[qualname] = "removed"
            elif ast.unparse(self.defined[qualname]) != ast.unparse(other.defined[qualname]):
                changed[qualname] = "modified"
        return changed

    def changed_modules(self, other: "_Model") -> set[str]:
        changed = set()
        for module in set(self.module_level) | set(other.module_level):
            if self._module_level_key(module) != other._module_level_key(module):
                changed.add(module)
        return changed

    def _module_level_key(self, module: str) -> str:
        nodes = [
            node for node in self.module_level.get(module, [])
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef,
                                     ast.Import, ast.ImportFrom))
        ]
        return "\n".join(ast.unparse(node) for node in nodes)

    def forward(self) -> dict[str, set[str]]:
        return {
            qualname: {
                edge["target"] for edge in edges
                if edge["kind"] == "project" and edge["target"]
            }
            for qualname, edges in self.edges.items()
        }

    def unknown_functions(self) -> set[str]:
        return {
            qualname for qualname, edges in self.edges.items()
            if any(edge["kind"] == "unknown" for edge in edges)
        }

    def opaque_count(self, module: str) -> int:
        return sum(
            1
            for qualname, edges in self.edges.items()
            if self.module_of.get(qualname) == module
            for edge in edges
            if edge["kind"] == "opaque"
        )


def _short_source(node: ast.AST, limit: int = 70) -> str:
    try:
        text = ast.unparse(node)
    except Exception:  # noqa: BLE001 - unparse is best effort
        return type(node).__name__
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1] + "…"


def _reverse(adjacency: dict[str, set[str]]) -> dict[str, set[str]]:
    reverse: dict[str, set[str]] = {key: set() for key in adjacency}
    for caller, callees in adjacency.items():
        for callee in callees:
            reverse.setdefault(callee, set()).add(caller)
    return reverse


def _edge_line(model: "_Model", caller: str, callee: str) -> int:
    for edge in model.edges.get(caller, []):
        if edge["kind"] == "project" and edge["target"] == callee:
            return edge["line"]
    return 0


def _paths_to(targets: set[str], adjacency: dict[str, set[str]]) -> dict[str, list[str]]:
    """Shortest resolved call path from each function to any target."""
    reverse = _reverse(adjacency)
    paths: dict[str, list[str]] = {}
    frontier = [(target, [target]) for target in sorted(targets)]
    seen = set(targets)
    steps = 0
    while frontier and steps < MAX_PATHS_SCANNED:
        next_frontier = []
        for node, path in frontier:
            for caller in sorted(reverse.get(node, ())):
                steps += 1
                if caller in seen or steps >= MAX_PATHS_SCANNED:
                    continue
                seen.add(caller)
                caller_path = [caller, *path]
                paths[caller] = caller_path
                next_frontier.append((caller, caller_path))
        frontier = next_frontier
    return paths


def _dedupe_dicts(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen = set()
    unique = []
    for item in items:
        key = json.dumps(item, sort_keys=True)
        if key in seen:
            continue
        seen.add(key)
        unique.append(item)
    return unique


def _counts(per_file: dict[str, dict[str, Any]], key: str) -> dict[str, int]:
    counts: dict[str, int] = {}
    for entry in per_file.values():
        counts[entry[key]] = counts.get(entry[key], 0) + 1
    return counts


def _stem(filename: str) -> str:
    return filename[:-3] if filename.endswith(".py") else filename


def _stems(files: dict[str, str]) -> dict[str, str]:
    return {_stem(name): source for name, source in files.items()}


def import_edges(files: dict[str, str]) -> dict[str, list[str]]:
    """Project-internal import edges, from the same AST pass the labels use.

    ``{"cart.py": ["pricing.py"]}`` means cart imports pricing. Kept as its own
    function because an import is not a call: the call graph above answers
    "which function reaches the change", this answers "which module mentions it".
    Only project-internal imports are returned; standard-library and third-party
    imports are not part of the graph.
    """
    model = _Model(_stems(files))
    # Report real file names, not the stems the model works in.
    name_of = {_stem(name): name for name in files}
    edges: dict[str, list[str]] = {}
    for stem in model.files:
        targets = set()
        for entry in model.imports.get(stem, {}).values():
            if entry[0] in {"module", "symbol"} and entry[1] in model.files:
                targets.add(entry[1])
        edges[name_of[stem]] = [name_of[target] for target in sorted(targets, key=name_of.get)]
    return edges


def analyse(old_files: dict[str, str], new_files: dict[str, str]) -> dict[str, Any]:
    """Static impact: changed functions, resolved callers, and where resolution stops."""
    old_model = _Model(_stems(old_files))
    new_model = _Model(_stems(new_files))
    changed = old_model.changed_functions(new_model)
    changed_modules = old_model.changed_modules(new_model) | new_model.changed_modules(old_model)

    per_file: dict[str, dict[str, Any]] = {}
    for module in sorted(set(old_model.files) | set(new_model.files)):
        per_file[module] = {
            "name": f"{module}.py",
            "static": "NO CALL PATH",
            "changed_functions": [],
            "changed_functions_detail": [],
            "module_level_changed": module in changed_modules,
            "paths": [],
            "unresolved": [],
            "opaque_calls": old_model.opaque_count(module) + new_model.opaque_count(module),
            "notes": [],
        }

    for qualname, kind in sorted(changed.items()):
        module = new_model.module_of.get(qualname) or old_model.module_of.get(qualname) or ""
        if module in per_file:
            per_file[module]["changed_functions"].append(qualname)
            per_file[module]["changed_functions_detail"].append(
                {"qualname": qualname, "change": kind}
            )

    for model_label, model in (("old", old_model), ("new", new_model)):
        changed_here = {qualname for qualname in model.defined if qualname in changed}
        adjacency = model.forward()
        for qualname, path in _paths_to(changed_here, adjacency).items():
            module = model.module_of[qualname]
            if module in per_file:
                per_file[module]["paths"].append({
                    "path": " -> ".join(path), "version": model_label,
                })
        direct_unknown = model.unknown_functions()
        reached_unknown = _paths_to(direct_unknown, adjacency)
        for qualname in direct_unknown:
            reached_unknown[qualname] = [qualname]
        for qualname, path in reached_unknown.items():
            module = model.module_of.get(qualname)
            if module not in per_file:
                continue
            if len(path) == 1:
                for edge in model.edges.get(qualname, []):
                    if edge["kind"] != "unknown":
                        continue
                    per_file[module]["unresolved"].append({
                        "function": qualname,
                        "line": edge["line"],
                        "expression": edge["expression"],
                        "reason": edge["reason"],
                        "via": None,
                        "version": model_label,
                    })
            else:
                per_file[module]["unresolved"].append({
                    "function": qualname,
                    "line": _edge_line(model, qualname, path[1]),
                    "expression": path[1],
                    "reason": "calls a function whose own calls cannot be resolved",
                    "via": " -> ".join(path),
                    "version": model_label,
                })
        for module, entry in per_file.items():
            if any(item["version"] == model_label for item in entry["paths"]):
                if entry["static"] in {"NO CALL PATH", "UNKNOWN"}:
                    entry["static"] = "LINKED"
            elif any(item["version"] == model_label for item in entry["unresolved"]):
                if entry["static"] == "NO CALL PATH":
                    entry["static"] = "UNKNOWN"

    for module, entry in per_file.items():
        if entry["changed_functions"] or entry["module_level_changed"]:
            entry["static"] = "CHANGED"
        if entry["opaque_calls"]:
            entry["notes"].append(
                f"{entry['opaque_calls']} call(s) on values the analyser cannot type (for example "
                "`value.strip()` or `table.get(key)`) were treated as outside this project."
            )
        if entry["static"] == "CHANGED" and entry["unresolved"]:
            entry["notes"].append("This file also contains calls the analyser cannot resolve.")
        if entry["static"] == "LINKED" and entry["unresolved"]:
            entry["notes"].append(
                "A resolved path reaches the change, and this file also calls something unresolvable."
            )
        entry["paths"] = sorted(_dedupe_dicts(entry["paths"]),
                                key=lambda item: (item["version"], len(item["path"])))
        entry["paths"] = entry["paths"][:MAX_REPORTED_PATHS]
        entry["unresolved"] = _dedupe_dicts(entry["unresolved"])

    return {
        "files": per_file,
        "changed_functions": sorted(changed),
        "counts": _counts(per_file, "static"),
    }


# ---------------------------------------------------------------------------
# Runtime observation


class _ProjectSnapshot:
    """Register project modules for the duration of one run, then restore."""

    def __init__(self, files: dict[str, str]) -> None:
        self.files = files
        self.saved = {name: sys.modules.get(name) for name in files}
        self.modules: dict[str, types.ModuleType] = {}

    def __enter__(self) -> "_ProjectSnapshot":
        for name in self.files:
            module = types.ModuleType(name)
            module.__file__ = f"{PROJECT_PREFIX}{name}.py"
            sys.modules[name] = module
            self.modules[name] = module
        for name in self._order():
            module = self.modules[name]
            exec(compile(self.files[name], module.__file__, "exec"), module.__dict__)
        return self

    def __exit__(self, *exc_info: object) -> None:
        for name, previous in self.saved.items():
            if previous is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = previous

    def _order(self) -> list[str]:
        dependencies: dict[str, set[str]] = {}
        for name, source in self.files.items():
            try:
                tree = ast.parse(source)
            except SyntaxError:
                dependencies[name] = set()
                continue
            needed = set()
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    needed.update(alias.name.split(".", 1)[0] for alias in node.names)
                elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
                    needed.add(node.module.split(".", 1)[0])
            dependencies[name] = {
                item for item in needed if item in self.files and item != name
            }
        ordered: list[str] = []
        state: dict[str, int] = {}

        def visit(name: str) -> None:
            if state.get(name):
                return
            state[name] = 1
            for dependency in sorted(dependencies.get(name, ())):
                visit(dependency)
            state[name] = 2
            ordered.append(name)

        for name in sorted(self.files):
            visit(name)
        return ordered


def _safe_repr(value: Any) -> str:
    try:
        return repr(value)
    except BaseException:  # noqa: BLE001
        return "<unreprable>"


def _fingerprint(value: Any, limit: int = 140) -> str:
    try:
        text = json.dumps(value, sort_keys=True, default=_safe_repr, ensure_ascii=False)
    except Exception:  # noqa: BLE001 - never let display break a run
        text = _safe_repr(value)
    text = re.sub(r"0x[0-9a-fA-F]+", "0x?", text)
    return text if len(text) <= limit else text[: limit - 1] + "…"


def _display(value: Any, limit: int = 200) -> str:
    text = _safe_repr(value)
    return text if len(text) <= limit else text[: limit - 1] + "…"


def _run_project(files: dict[str, str], entry: str, args: list[Any]) -> dict[str, Any]:
    module_name, _, function_name = entry.rpartition(".")
    if not module_name or module_name not in files:
        raise ValueError(f"entry point {entry!r} is not in the project")
    trace: dict[str, list[dict[str, Any]]] = {name: [] for name in files}
    dropped: dict[str, int] = {name: 0 for name in files}

    def tracer(frame, event, arg):
        filename = frame.f_code.co_filename
        if not filename.startswith(PROJECT_PREFIX):
            return None
        module = filename[len(PROJECT_PREFIX):]
        if module.endswith(".py"):
            module = module[:-3]
        bucket = trace.setdefault(module, [])
        if event == "call":
            frame.f_trace_lines = False
            if len(bucket) < MAX_EVENTS_PER_MODULE:
                bucket.append({
                    "event": "call",
                    "function": frame.f_code.co_name,
                    "args": {
                        name: _fingerprint(value)
                        for name, value in sorted(frame.f_locals.items())
                    },
                })
            else:
                dropped[module] = dropped.get(module, 0) + 1
        elif event == "return":
            if len(bucket) < MAX_EVENTS_PER_MODULE:
                bucket.append({
                    "event": "return",
                    "function": frame.f_code.co_name,
                    "value": _fingerprint(arg),
                })
        elif event == "exception":
            if len(bucket) < MAX_EVENTS_PER_MODULE:
                exception_type, exception_value, _ = arg
                bucket.append({
                    "event": "raise",
                    "function": frame.f_code.co_name,
                    "type": getattr(exception_type, "__name__", str(exception_type)),
                    "message": _fingerprint(str(exception_value)),
                })
        return tracer

    with _ProjectSnapshot(files):
        module = sys.modules[module_name]
        function = getattr(module, function_name, None)
        if not callable(function):
            return {
                "outcome": {"status": "error", "message": f"{entry} is not callable"},
                "trace": {name: [] for name in files},
                "dropped": {},
            }
        sys.settrace(tracer)
        try:
            value = function(*json.loads(json.dumps(args)))
        except BaseException as exc:  # noqa: BLE001 - the failure is the observation
            outcome = {
                "status": "exception",
                "type": type(exc).__name__,
                "message": _fingerprint(str(exc)),
            }
        else:
            outcome = {
                "status": "value",
                "value": _fingerprint(value),
                "value_repr": _display(value),
                "type": type(value).__name__,
            }
        finally:
            sys.settrace(None)

    return {
        "outcome": outcome,
        "trace": trace,
        "dropped": {name: count for name, count in dropped.items() if count},
    }


def _describe_event(event: dict[str, Any] | None) -> str:
    if event is None:
        return "(no event)"
    if event["event"] == "call":
        arguments = ", ".join(f"{name}={value}" for name, value in event["args"].items())
        return f"{event['function']}({arguments})"
    if event["event"] == "return":
        return f"{event['function']} returned {event['value']}"
    return f"{event['function']} raised {event['type']}: {event['message']}"


def _first_difference(old_events: list[dict[str, Any]],
                      new_events: list[dict[str, Any]]) -> dict[str, Any] | None:
    for index in range(max(len(old_events), len(new_events))):
        old = old_events[index] if index < len(old_events) else None
        new = new_events[index] if index < len(new_events) else None
        if old == new:
            continue
        if old is None or new is None:
            return {
                "kind": "length",
                "detail": (
                    f"the old version recorded {len(old_events)} events, "
                    f"the new version {len(new_events)}"
                ),
                "old": _describe_event(old),
                "new": _describe_event(new),
            }
        return {
            "kind": old["event"] if old["event"] == new["event"] else "order",
            "old": _describe_event(old),
            "new": _describe_event(new),
            "detail": f"event {index + 1} of {max(len(old_events), len(new_events))}",
        }
    return None


def observe(
    old_files: dict[str, str],
    new_files: dict[str, str],
    entry: str,
    inputs: list[list[Any]],
    *,
    deadline: float | None = None,
) -> dict[str, Any]:
    """Run both versions for every input and compare the per-file traces."""
    old_stems, new_stems = _stems(old_files), _stems(new_files)
    runs = []
    for index, args in enumerate(inputs):
        if deadline is not None and time.monotonic() > deadline:
            raise TimeoutError("observation budget exhausted")
        old_run = _run_project(old_stems, entry, args)
        new_run = _run_project(new_stems, entry, args)
        runs.append({
            "index": index,
            "args": args,
            "display": f"{entry}({', '.join(_safe_repr(value) for value in args)})",
            "old": old_run,
            "new": new_run,
            "entry_differs": old_run["outcome"] != new_run["outcome"],
        })

    per_file: dict[str, dict[str, Any]] = {}
    for module in sorted(set(old_stems) | set(new_stems)):
        exercised: list[int] = []
        differing: list[int] = []
        first: dict[str, Any] | None = None
        first_input: dict[str, Any] | None = None
        for run in runs:
            old_events = run["old"]["trace"].get(module, [])
            new_events = run["new"]["trace"].get(module, [])
            if old_events or new_events:
                exercised.append(run["index"] + 1)
            if old_events != new_events:
                differing.append(run["index"] + 1)
                if first is None:
                    first = _first_difference(old_events, new_events)
                    first_input = {"index": run["index"] + 1, "display": run["display"]}
        if not exercised:
            status = "NOT EXERCISED"
        elif differing:
            status = "CHANGED"
        else:
            status = "SAME"
        per_file[f"{module}.py"] = {
            "name": f"{module}.py",
            "observed": status,
            "inputs_exercised": exercised,
            "inputs_differing": differing,
            "first_difference": first,
            "first_difference_input": first_input,
        }

    return {
        "entry": entry,
        "files": per_file,
        "runs": [
            {
                "index": run["index"],
                "display": run["display"],
                "old": run["old"]["outcome"],
                "new": run["new"]["outcome"],
                "differs": run["entry_differs"],
            }
            for run in runs
        ],
        "entry_differing_inputs": [run["index"] + 1 for run in runs if run["entry_differs"]],
        "counts": _counts(per_file, "observed"),
    }


def impact(
    old_files: dict[str, str],
    new_files: dict[str, str],
    entry: str,
    inputs: list[list[Any]],
    *,
    budget_ms: int | None = None,
) -> dict[str, Any]:
    module_name, _, function_name = entry.rpartition(".")
    known = {_stem(name) for name in old_files} & {_stem(name) for name in new_files}
    if not function_name or _stem(module_name) not in known:
        raise ValueError(
            f"entry point {entry!r} names a module that is not in the project "
            f"(files: {', '.join(sorted(known))})"
        )
    started = time.monotonic()
    deadline = started + budget_ms / 1000.0 if budget_ms is not None else None
    static = analyse(old_files, new_files)
    observed = observe(old_files, new_files, entry, inputs, deadline=deadline)

    files = []
    for module in sorted(static["files"]):
        static_entry = static["files"][module]
        observed_entry = observed["files"][static_entry["name"]]
        files.append({
            "name": static_entry["name"],
            "static": static_entry["static"],
            "observed": observed_entry["observed"],
            "changed_functions": static_entry["changed_functions_detail"],
            "module_level_changed": static_entry["module_level_changed"],
            "paths": static_entry["paths"],
            "unresolved": static_entry["unresolved"],
            "opaque_calls": static_entry["opaque_calls"],
            "notes": static_entry["notes"],
            "inputs_exercised": observed_entry["inputs_exercised"],
            "inputs_differing": observed_entry["inputs_differing"],
            "first_difference": observed_entry["first_difference"],
            "first_difference_input": observed_entry["first_difference_input"],
        })

    return {
        "entry": entry,
        "files": files,
        "runs": observed["runs"],
        "entry_differing_inputs": observed["entry_differing_inputs"],
        "summary": {
            "static": static["counts"],
            "observed": observed["counts"],
            "changed_functions": len(static["changed_functions"]),
            "linked_but_unaffected": [
                entry_["name"] for entry_ in files
                if entry_["static"] == "LINKED" and entry_["observed"] == "SAME"
            ],
            "no_call_path_but_observed_changed": [
                entry_["name"] for entry_ in files
                if entry_["static"] == "NO CALL PATH" and entry_["observed"] == "CHANGED"
            ],
            "unchanged_sources_observed_changed": [
                entry_["name"] for entry_ in files
                if entry_["static"] != "CHANGED" and entry_["observed"] == "CHANGED"
            ],
        },
        "changed_functions": static["changed_functions"],
        "limits": LIMITS,
        "engine": "swc_project",
        "runtime": {"python": sys.version.split()[0]},
        "elapsed_ms": int((time.monotonic() - started) * 1000),
    }


def impact_json(request_json: str) -> str:
    """Entry point used by the page. Takes and returns JSON text."""
    request = json.loads(request_json)
    old_files = request["old"]
    new_files = request["new"]
    if not isinstance(old_files, dict) or not isinstance(new_files, dict):
        raise ValueError("old and new must be mappings of file name to source")
    if set(old_files) != set(new_files):
        raise ValueError("both versions must contain the same file names")
    if len(old_files) > 40:
        raise ValueError("projects with more than 40 files are not supported here")
    inputs = request.get("inputs") or []
    if not isinstance(inputs, list) or not all(isinstance(item, list) for item in inputs):
        raise ValueError("inputs must be a list of positional argument lists")
    return json.dumps(
        impact(old_files, new_files, request["entry"], inputs, budget_ms=request.get("budget_ms")),
        ensure_ascii=False,
    )

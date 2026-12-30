#!/usr/bin/env python3
"""swc diff — which files a change touches, and what actually ran.

A prototype command, deliberately outside the installable package: the interface
is still moving, and ``src/swc/compare.py`` must stay untouched.

    tools/swc_diff.py --pair web/examples/cart_pricing
    tools/swc_diff.py --repo . --base HEAD~1 --head HEAD --dir app [--spec runs.json]

Two answers per file, never merged::

    STATIC     CHANGED / LINKED / UNKNOWN / NO CALL PATH — from web/py/swc_project.py
    IMPORTS    project modules this file imports        — an import is not a call
    CALLS      resolved call paths into a changed function
    OBSERVED   DIFFERENT / SAME / NOT EXERCISED / NOT TESTED — a real run

Observed is evidence. IMPORTS and CALLS are leads. NOT TESTED is neither, and the
report says so on its last two lines. Nothing here claims complete impact
coverage: it covers the prepared runs it was given and the call sites the
analyser could resolve.

Observed evidence comes from executing both revisions, never from reading them:

* ``--sandbox host`` runs the engine module (``web/py/swc_project.py``) on the
  local CPython.
* ``--sandbox pyodide`` runs the same module inside Pyodide, which is the module
  the page's worker imports.
* ``--sandbox auto`` (the default) prefers Pyodide when ``node`` and
  ``web/vendor/pyodide`` are present, and says which one it used.

Every prepared run names its own entry point and its own inputs. A caller with
no prepared inputs is NOT TESTED; the changed callee's inputs are never pushed
into a caller with a different signature.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
ENGINE_DIR = ROOT / "web" / "py"
if str(ENGINE_DIR) not in sys.path:
    sys.path.insert(0, str(ENGINE_DIR))

# Imported after the path is set: the CLI never carries a second copy of the parser.
import swc_project

BRIDGE = ROOT / "tools" / "pyodide_impact_request.mjs"
VENDOR = ROOT / "web" / "vendor" / "pyodide" / "pyodide.js"

DISPLAY = {
    "CHANGED": "DIFFERENT",
    "SAME": "SAME",
    "NOT EXERCISED": "NOT EXERCISED",
    "NOT TESTED": "NOT TESTED",
}

VOCABULARY = (
    "Observed is evidence. IMPORTS and CALLS are leads. NOT TESTED is neither.",
    "Not complete impact coverage: prepared runs and resolved call sites only.",
)


# ---------------------------------------------------------------------------
# Inputs


@dataclass
class Run:
    """One prepared entry point with its own valid inputs."""

    entry: str
    inputs: list[list[Any]]
    note: str = ""


@dataclass
class Target:
    label: str
    old: dict[str, str]
    new: dict[str, str]
    runs: list[Run] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


class UsageError(SystemExit):
    def __init__(self, message: str) -> None:
        super().__init__(f"swc diff: {message}")


def _read_tree(directory: Path, files: list[str]) -> dict[str, str]:
    tree = {}
    for name in files:
        path = directory / name
        if not path.is_file():
            raise UsageError(f"missing {path}")
        tree[name] = path.read_text(encoding="utf-8")
    return tree


def load_pair(directory: Path) -> Target:
    """A prepared project: ``meta.json`` plus ``old/`` and ``new/`` trees."""
    meta_path = directory / "meta.json"
    if not meta_path.is_file():
        raise UsageError(f"{directory} has no meta.json")
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    files = sorted(meta["files"])
    runs = [Run(
        entry=meta["entry"],
        inputs=[item["args"] for item in meta["inputs"]],
        note="prepared inputs",
    )]
    return Target(
        label=directory.name,
        old=_read_tree(directory / "old", files),
        new=_read_tree(directory / "new", files),
        runs=runs,
        notes=[meta.get("note", "")],
    )


def _git(repo: Path, *args: str) -> str:
    completed = subprocess.run(
        ["git", "-C", str(repo), *args], text=True, capture_output=True, check=False,
    )
    if completed.returncode != 0:
        raise UsageError(f"git {' '.join(args)} failed: {completed.stderr.strip()}")
    return completed.stdout


def load_git(repo: Path, base: str, head: str, directory: str) -> Target:
    """Both revisions of a flat project directory inside a git repository."""
    skipped: list[str] = []

    def tree(revision: str) -> dict[str, str]:
        listing = _git(repo, "ls-tree", "-r", "--name-only", revision, "--", directory)
        files: dict[str, str] = {}
        for path in listing.splitlines():
            if not path.endswith(".py"):
                continue
            relative = Path(path).relative_to(directory)
            if relative.parent != Path("."):
                skipped.append(path)
                continue
            files[relative.name] = _git(repo, "show", f"{revision}:{path}")
        return files

    old = tree(base)
    new = tree(head)
    if not old and not new:
        raise UsageError(f"no Python files under {directory!r} at {base} or {head}")
    notes = [f"revisions {base}..{head}, directory {directory}"]
    if skipped:
        notes.append(
            f"skipped {len(skipped)} file(s) in subdirectories: this analyser reads a flat "
            "module layout (imports are top-level module names)"
        )
    return Target(label=f"{directory} {base}..{head}", old=old, new=new, notes=notes)


def load_spec(path: Path) -> list[Run]:
    data = json.loads(path.read_text(encoding="utf-8"))
    items = data.get("runs") if isinstance(data, dict) else data
    if not isinstance(items, list) or not items:
        raise UsageError(f"{path}: expected {{'runs': [...]}} with at least one entry")
    runs = []
    for item in items:
        entry = item.get("entry")
        if not isinstance(entry, str) or "." not in entry:
            raise UsageError(f"{path}: every run needs an entry point like 'module.function'")
        inputs = item.get("inputs") or []
        if not isinstance(inputs, list) or not all(isinstance(args, list) for args in inputs):
            raise UsageError(f"{path}: inputs must be a list of positional argument lists")
        runs.append(Run(entry=entry, inputs=inputs, note=item.get("note", "")))
    return runs


# ---------------------------------------------------------------------------
# Static pass


def invert_imports(edges: dict[str, list[str]]) -> dict[str, list[str]]:
    """file -> files that import it."""
    importers: dict[str, list[str]] = {}
    for source, targets in edges.items():
        importers.setdefault(source, [])
        for target in targets:
            importers.setdefault(target, []).append(source)
    for names in importers.values():
        names.sort()
    return importers


def indirect_importers(name: str, importers: dict[str, list[str]]) -> list[tuple[str, list[str]]]:
    """Walk importers upwards, returning (file, chain) for everything above the direct ones."""
    found: dict[str, list[str]] = {}
    frontier = [(name, [name])]
    seen = {name}
    while frontier:
        current, chain = frontier.pop(0)
        for importer in importers.get(current, []):
            if importer in seen:
                continue
            seen.add(importer)
            path = [importer, *chain]
            found[importer] = path
            frontier.append((importer, path))
    direct = set(importers.get(name, []))
    return sorted((item for item in found.items() if item[0] not in direct),
                  key=lambda item: (len(item[1]), item[0]))


def static_pass(target: Target) -> dict[str, Any]:
    raw = swc_project.analyse(target.old, target.new)
    # analyse() keys its per-file entries by module stem; the report speaks in
    # file names, so re-key once here rather than at every call site.
    analysis = {
        **raw,
        "files": {entry["name"]: entry for entry in raw["files"].values()},
    }
    edges_new = swc_project.import_edges(target.new)
    edges_old = swc_project.import_edges(target.old)
    deleted = sorted(set(target.old) - set(target.new))
    gone = set(deleted)
    # Merge, do not overwrite: dropping an import in the new revision must not
    # erase the fact that the old revision wrote it.
    merged = {
        source: sorted(set(edges_old.get(source, [])) | set(edges_new.get(source, [])))
        for source in set(edges_old) | set(edges_new)
    }
    # A module that no longer exists is neither external nor resolved: anyone who
    # imports it is UNKNOWN, because the import fails before any call happens.
    deleted_imports = {
        source: [name for name in targets if name in gone]
        for source, targets in merged.items()
        if set(targets) & gone
    }
    return {
        "analysis": analysis,
        "imports": merged,
        "importers": invert_imports(merged),
        "deleted": deleted,
        "deleted_imports": deleted_imports,
        "added": sorted(set(target.new) - set(target.old)),
        "files": sorted(set(target.old) | set(target.new) | set(analysis["files"])),
    }


# ---------------------------------------------------------------------------
# Observed pass


def observe_host(target: Target, runs: list[Run]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    documents = []
    for run in runs:
        try:
            document = swc_project.observe(target.old, target.new, run.entry, run.inputs)
        except Exception as exc:  # noqa: BLE001 - a failed run is a finding
            documents.append({"entry": run.entry, "error": f"{type(exc).__name__}: {exc}"})
            continue
        documents.append(document)
    return documents, {"sandbox": "host", "python": sys.version.split()[0]}


def observe_pyodide(target: Target, runs: list[Run]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    request = {
        "old": target.old,
        "new": target.new,
        "runs": [{"entry": run.entry, "inputs": run.inputs} for run in runs],
    }
    with tempfile.TemporaryDirectory() as scratch:
        request_path = Path(scratch) / "request.json"
        request_path.write_text(json.dumps(request), encoding="utf-8")
        completed = subprocess.run(
            ["node", str(BRIDGE), str(request_path)], text=True, capture_output=True,
            check=False, timeout=300, cwd=str(ROOT),
        )
    if completed.returncode != 0:
        detail = (completed.stderr or completed.stdout).strip().splitlines()
        raise UsageError(f"the Pyodide sandbox failed: {detail[-1] if detail else 'no output'}")
    payload = json.loads(completed.stdout)
    return payload["documents"], {**payload["runtime"], "sandbox": "pyodide"}


def choose_sandbox(requested: str) -> str:
    if requested != "auto":
        return requested
    if shutil.which("node") and VENDOR.is_file() and BRIDGE.is_file():
        return "pyodide"
    return "host"


def merge_observed(documents: list[dict[str, Any]], files: list[str]) -> dict[str, dict[str, Any]]:
    """One observed verdict per file, aggregated across every prepared run."""
    merged = {
        name: {
            "observed": "NOT TESTED",
            "entered_by": [],
            "evidence": None,
            "errors": [],
        }
        for name in files
    }
    for document in documents:
        if "error" in document:
            for name in files:
                merged[name]["errors"].append(f"{document['entry']}: {document['error']}")
            continue
        for name, entry in document["files"].items():
            slot = merged.setdefault(name, {"observed": "NOT TESTED", "entered_by": [],
                                            "evidence": None, "errors": []})
            if entry["observed"] == "NOT EXERCISED":
                continue
            slot["entered_by"].append(document["entry"])
            if entry["observed"] == "CHANGED":
                slot["observed"] = "CHANGED"
                if slot["evidence"] is None:
                    slot["evidence"] = _evidence(document, entry, name)
            elif slot["observed"] != "CHANGED":
                slot["observed"] = "SAME"
    for slot in merged.values():
        if slot["observed"] == "NOT TESTED" and slot["entered_by"]:
            slot["observed"] = "SAME"
    return merged


def _outcome_text(outcome: dict[str, Any]) -> str:
    if outcome.get("status") == "value":
        return f"returned {outcome.get('value_repr') or outcome.get('value')}"
    if outcome.get("status") == "exception":
        return f"raised {outcome.get('type')}: {outcome.get('message')}"
    return str(outcome.get("message") or outcome.get("status"))


def _evidence(document: dict[str, Any], entry: dict[str, Any], name: str) -> dict[str, Any]:
    """Prefer the entry point's own old/new outputs; fall back to the first event."""
    chosen = entry.get("first_difference_input")
    index = (chosen or {}).get("index", 1) - 1
    runs = document.get("runs") or []
    if 0 <= index < len(runs):
        run = runs[index]
        if run.get("differs"):
            return {
                "kind": "entry",
                "entry": document["entry"],
                "input": run["display"],
                "old": _outcome_text(run["old"]),
                "new": _outcome_text(run["new"]),
            }
    difference = entry.get("first_difference") or {}
    return {
        "kind": "event",
        "entry": document["entry"],
        "input": (chosen or {}).get("display", "(unknown input)"),
        "old": f"{difference.get('old', '(no event)')} (recorded in {name})",
        "new": f"{difference.get('new', '(no event)')} (recorded in {name})",
    }


def observed_pass(target: Target, sandbox: str) -> tuple[
    dict[str, dict[str, Any]], dict[str, Any], list[dict[str, Any]]
]:
    if not target.runs:
        return {}, {"sandbox": "none", "reason": "no prepared runs were given"}, []
    if sandbox == "pyodide":
        documents, runtime = observe_pyodide(target, target.runs)
    else:
        documents, runtime = observe_host(target, target.runs)
    files = sorted(set(target.old) | set(target.new))
    return merge_observed(documents, files), runtime, documents


def run_notes(documents: list[dict[str, Any]]) -> list[str]:
    """Prepared runs that could not produce evidence, said out loud.

    A run whose arguments do not fit raises on both revisions: that is a mistake
    in the spec, not a SAME verdict, and the report must not hide it.
    """
    notes = []
    for document in documents:
        if "error" in document:
            continue
        for run in document.get("runs", []):
            old = run.get("old") or {}
            new = run.get("new") or {}
            raised_old = old.get("status") == "exception"
            raised_new = new.get("status") == "exception"
            if not (raised_old or raised_new):
                continue
            if raised_old and raised_new:
                notes.append(
                    f"{run['display']} raised {old.get('type')} on both revisions "
                    f"— not evidence either way"
                )
            else:
                side, outcome = ("old", old) if raised_old else ("new", new)
                notes.append(
                    f"{run['display']} raised {outcome.get('type')} on the {side} "
                    f"revision — only one side could be exercised"
                )
    return notes


# ---------------------------------------------------------------------------
# Rendering


STATIC_REASONS = {
    "CHANGED": "this file's own source changed",
    "LINKED": "a resolved call path reaches a changed function",
    "UNKNOWN": "a call on the path could not be resolved",
    "NO CALL PATH": "no resolved call path to a changed function",
}


def _static_line(name: str, analysis: dict[str, Any], deleted: set[str],
                 deleted_imports: dict[str, list[str]] | None = None) -> tuple[str, str]:
    entry = analysis["files"].get(name)
    if entry is None:
        return "UNKNOWN", "not part of either revision's analysed set"
    label = entry["static"]
    if name in deleted:
        return label, "deleted in the new revision"
    missing = (deleted_imports or {}).get(name)
    if missing and label != "CHANGED":
        # A resolved path into a module that no longer exists is not a live path:
        # the import fails before any call happens.
        return "UNKNOWN", (
            f"imports {', '.join(missing)}, which does not exist in the new revision"
        )
    if label == "CHANGED":
        changed = [
            f"{item['qualname']} ({item['change']})"
            for item in entry.get("changed_functions_detail", [])
        ]
        if changed:
            return label, ", ".join(changed)
        if entry["module_level_changed"]:
            return label, "module-level code differs"
        return label, STATIC_REASONS[label]
    if label == "LINKED" and entry["paths"]:
        return label, f"call path: {entry['paths'][0]['path']}"
    if label == "UNKNOWN" and entry["unresolved"]:
        item = entry["unresolved"][0]
        via = f" (via {item['via']})" if item.get("via") else ""
        return label, f"line {item['line']}: {item['expression']} — {item['reason']}{via}"
    return label, STATIC_REASONS[label]


def _note(static_label: str, observed: str, name: str) -> str | None:
    if static_label == "LINKED" and observed == "SAME":
        return "linked, not observed to change: dependency is not impact"
    if static_label in {"NO CALL PATH", "UNKNOWN"} and observed == "CHANGED":
        return "no resolved call path, yet observed to change: its arguments moved"
    if observed == "NOT EXERCISED":
        return "no prepared input entered this file: no evidence either way"
    if observed == "NOT TESTED":
        return "no prepared run covers this file: NOT TESTED"
    return None


def render(target: Target, static: dict[str, Any], observed: dict[str, dict[str, Any]],
           runtime: dict[str, Any], sandbox: str,
           documents: list[dict[str, Any]] | None = None) -> str:
    analysis = static["analysis"]
    importers = static["importers"]
    deleted = set(static["deleted"])
    lines = [f"Change: {target.label}"]
    for note in target.notes:
        if note:
            lines.append(f"Note:   {note}")
    if target.runs:
        lines.append("Runs:   " + "; ".join(
            f"{run.entry} on {len(run.inputs)} input(s)" + (f" [{run.note}]" if run.note else "")
            for run in target.runs
        ))
    else:
        lines.append("Runs:   none — every observed label below is NOT TESTED")
    for note in run_notes(documents or []):
        lines.append(f"Raised: {note}")
    if not analysis["changed_functions"] and not static["deleted"] and not static["added"]:
        lines.append("Note:   no function changed between the two revisions")
    lines.append("")

    counters_static = {label: 0 for label in swc_project.STATIC_LABELS}
    counters_observed = {"DIFFERENT": 0, "SAME": 0, "NOT EXERCISED": 0, "NOT TESTED": 0}

    for name in static["files"]:
        label, reason = _static_line(name, analysis, deleted, static.get("deleted_imports"))
        counters_static[label] = counters_static.get(label, 0) + 1
        lines.append(name)
        lines.append(f"  STATIC      {label} — {reason}")

        imports = static["imports"].get(name, [])
        if imports:
            lines.append(f"  IMPORTS     {', '.join(imports)}")
        direct = list(importers.get(name, []))
        indirect = indirect_importers(name, importers)
        if direct or indirect:
            parts = [f"{item} (direct)" for item in direct]
            parts += [f"{item} (indirect via {' -> '.join(chain[1:-1]) or item})"
                      for item, chain in indirect]
            lines.append(f"  IMPORTED-BY {'; '.join(parts)}")
        entry_static = analysis["files"].get(name) or {}
        for path in entry_static.get("paths", []):
            lines.append(f"  CALLS       {path['version']} call path: {path['path']}")
        for item in entry_static.get("unresolved", []):
            via = f" (via {item['via']})" if item.get("via") else ""
            lines.append(
                f"  UNRESOLVED  {item['version']} line {item['line']}: "
                f"{item['expression']} — {item['reason']}{via}"
            )

        slot = observed.get(name) or {"observed": "NOT TESTED", "evidence": None, "errors": []}
        value = slot["observed"]
        shown = DISPLAY[value]
        lines.append(f"  OBSERVED    {shown}")
        counters_observed[shown] = counters_observed.get(shown, 0) + 1
        evidence = slot.get("evidence")
        if evidence:
            lines.append(f"      input: {evidence['input']}")
            lines.append(f"      old:   {evidence['old']}")
            lines.append(f"      new:   {evidence['new']}")
        for error in slot.get("errors", [])[:1]:
            lines.append(f"      run failed: {error}")
        note = _note(label, value, name)
        if note:
            lines.append(f"  NOTE        {note}")
        lines.append("")

    runtime_text = (
        f"{runtime.get('sandbox', sandbox)} {runtime.get('python', '?')}"
        if runtime.get("python") else f"{sandbox} ({runtime.get('reason', 'not run')})"
    )
    lines.append("Summary     " + "  ".join(
        f"{label} {count}" for label, count in counters_static.items() if count
    ))
    lines.append("Observed    " + "  ".join(
        f"{label} {count}" for label, count in counters_observed.items() if count
    ))
    lines.append(f"Sandbox     {runtime_text}")
    lines.extend(VOCABULARY)
    return "\n".join(lines) + "\n"


def document(target: Target, static: dict[str, Any], observed: dict[str, dict[str, Any]],
             runtime: dict[str, Any],
             documents: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    files = []
    for name in static["files"]:
        label, reason = _static_line(
            name, static["analysis"], set(static["deleted"]), static.get("deleted_imports")
        )
        slot = observed.get(name) or {"observed": "NOT TESTED", "evidence": None, "errors": []}
        files.append({
            "path": name,
            "static": label,
            "static_reason": reason,
            "imports": static["imports"].get(name, []),
            "imported_by": static["importers"].get(name, []),
            "observed": DISPLAY[slot["observed"]],
            "observed_raw": slot["observed"],
            "evidence": slot.get("evidence"),
            "note": _note(label, slot["observed"], name),
        })
    return {
        "change": target.label,
        "runs": [{"entry": run.entry, "inputs": run.inputs, "note": run.note}
                 for run in target.runs],
        "files": files,
        "runtime": runtime,
        "run_notes": run_notes(documents or []),
        "vocabulary": list(VOCABULARY),
    }


# ---------------------------------------------------------------------------
# Entry point


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="swc diff",
        description="Report which files a change touches and what actually ran.",
    )
    pair = parser.add_argument_group("prepared project")
    pair.add_argument("--pair", type=Path, help="directory with meta.json, old/ and new/")
    git_group = parser.add_argument_group("git revisions")
    git_group.add_argument("--repo", type=Path, help="path to the git repository")
    git_group.add_argument("--base", help="base revision, e.g. HEAD~1")
    git_group.add_argument("--head", help="head revision, e.g. HEAD")
    git_group.add_argument("--dir", dest="directory", help="flat project directory inside the repo")
    parser.add_argument("--spec", type=Path,
                        help="JSON file with prepared runs: {'runs': [{'entry': ..., 'inputs': [...]}]}")
    parser.add_argument("--sandbox", choices=("auto", "host", "pyodide"), default="auto",
                        help="where to execute both revisions (default: pyodide when available)")
    parser.add_argument("--json", type=Path, help="also write the report as JSON")
    parser.add_argument("--fail-on-observed", action="store_true",
                        help="exit 1 if any file is observed to change")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.pair and (args.repo or args.base or args.head or args.directory):
        raise UsageError("use either --pair or --repo/--base/--head/--dir, not both")
    if args.pair:
        target = load_pair(args.pair)
    else:
        missing = [name for name in ("repo", "base", "head", "directory")
                   if getattr(args, name if name != "directory" else "directory") is None]
        if missing:
            raise UsageError("git mode needs --repo, --base, --head and --dir")
        target = load_git(args.repo, args.base, args.head, args.directory)

    if args.spec:
        target.runs = load_spec(args.spec)

    sandbox = choose_sandbox(args.sandbox)
    static = static_pass(target)
    observed, runtime, documents = observed_pass(target, sandbox)
    report = render(target, static, observed, runtime, sandbox, documents)
    sys.stdout.write(report)
    if args.json:
        args.json.write_text(
            json.dumps(document(target, static, observed, runtime, documents), indent=2) + "\n",
            encoding="utf-8",
        )
    if args.fail_on_observed:
        return 1 if any(slot["observed"] == "CHANGED" for slot in observed.values()) else 0
    return 0


if __name__ == "__main__":
    sys.exit(main())

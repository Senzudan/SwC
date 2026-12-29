#!/usr/bin/env python3
"""Run every existing case in both implementations and report every disagreement.

Reference implementation (the shipped one)
    ``swc.compare.compare`` — Hypothesis search plus the container program from
    ``src/swc/runner.py``. Docker is unavailable here, so the program runs in a
    host subprocess instead of a container. Isolation is lost; the program, the
    JSON protocol and the per-evaluation process lifetime are identical.

New implementation (the prototype)
    ``web/py/swc_engine.py`` inside Pyodide 0.27.8 / CPython 3.12.7, one fresh
    process per case, with the in-worker guard applied before any case code runs.

Three comparisons are made, so a disagreement can be attributed instead of just
counted:

* runtime:  container program on host CPython 3.11  vs  the same program in Pyodide
* port:     container program in Pyodide            vs  engine.evaluate in Pyodide
* end-to-end: container program on host             vs  engine.evaluate in Pyodide

Plus the verdict each comparator reaches for the case as a whole.

    python3 tools/run_differential.py               # run, write JSON + markdown
    python3 tools/run_differential.py --no-pyodide  # reference side only (fast)
"""

from __future__ import annotations

import argparse
import concurrent.futures
import datetime as dt
import importlib
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "web" / "py"))
sys.path.insert(0, str(ROOT / "tools"))

import host_runner  # noqa: E402

RESULTS = ROOT / "data" / "pyodide_differential.json"
REPORT = ROOT / "docs" / "pyodide-differential-report.md"
PYODIDE_DRIVER = ROOT / "tools" / "pyodide_case_runner.mjs"

SEED = 20250617
MAX_EXAMPLES = 18

# The same battery tools/run_phase2.py uses, so the reference verdicts here line up
# with the documented Phase 2 settings.
BATTERY = [
    [], [None], [0], [-1], [1], [""], ["é"], ["🙂"], [1.0], [-0.0],
    [[]], [[0]], [[1, 1]], [[3, 1, 3]], [[-1, 0, 1]], [[10**30]],
    [10**30], [10**30 + 1], [2**60 + 1], [1.25], [1.236],
    ["Straße"], ["café"], ["   "], [[3, 1, 2]],
]


def load_cases() -> list[dict[str, Any]]:
    cases: list[dict[str, Any]] = []
    for root, labelled in ((ROOT / "data" / "pairs", True), (ROOT / "data" / "holdout", False)):
        for case in sorted(path for path in root.iterdir() if path.is_dir()):
            inputs = json.loads((case / "inputs.json").read_text(encoding="utf-8"))
            metadata = json.loads((case / "meta.json").read_text(encoding="utf-8"))
            cases.append({
                "name": f"{root.name}/{case.name}",
                "group": root.name,
                "old": (case / "old.py").read_text(encoding="utf-8"),
                "new": (case / "new.py").read_text(encoding="utf-8"),
                "function_name": inputs["function_name"],
                "canonical_args": inputs["args"],
                "label": metadata.get("label") if labelled else None,
                "inputs": [list(inputs["args"]), *BATTERY],
                "seed": SEED + len(cases),
                "max_examples": MAX_EXAMPLES,
            })
    return cases


DISPLAY_ONLY_KEYS = {"value_repr"}


def canonical(evidence: dict[str, Any]) -> str:
    """Compare what both sides actually report, with memory addresses normalised.

    ``value_repr`` is dropped: the browser evaluator adds it so the page can show
    exact Python reprs, and the container has no such field. Everything that
    decides the verdict stays in the comparison.
    """
    trimmed = {key: value for key, value in evidence.items() if key not in DISPLAY_ONLY_KEYS}
    text = json.dumps(json.loads(json.dumps(trimmed, default=str)), sort_keys=True)
    return re.sub(r"0x[0-9a-fA-F]+", "0x?", text)


# --------------------------------------------------------------------------
# Reference side


def reference_case(case: dict[str, Any]) -> dict[str, Any]:
    # swc/__init__.py re-exports the compare *function*, which shadows the
    # submodule attribute, so the module is fetched from sys.modules by name.
    import importlib

    compare_module = importlib.import_module("swc.compare")
    try:
        verdict = compare_module.compare(
            case["old"], case["new"], case["function_name"],
            seed=case["seed"],
            max_examples=case["max_examples"],
            fixed_inputs=case["inputs"],
        )
    except Exception as exc:  # noqa: BLE001 - a crash is itself a result
        verdict = {
            "verdict": "NOT TESTED",
            "reason": f"comparison failed: {type(exc).__name__}: {exc}",
        }

    rows = []
    for args in case["inputs"]:
        rows.append({
            "old": host_runner.run_function(case["old"], case["function_name"], list(args), observe_mutation=True),
            "new": host_runner.run_function(case["new"], case["function_name"], list(args), observe_mutation=True),
        })
    return {
        "case": case["name"],
        "verdict": verdict,
        "rows": [{"old": canonical(row["old"]), "new": canonical(row["new"])} for row in rows],
    }


# --------------------------------------------------------------------------
# Pyodide side


def pyodide_case(case: dict[str, Any]) -> dict[str, Any]:
    payload = {
        "case": case["name"],
        "old": case["old"],
        "new": case["new"],
        "function_name": case["function_name"],
        "inputs": case["inputs"],
        "fixed_inputs": case["inputs"],
        "seed": case["seed"],
        "max_examples": case["max_examples"],
        "container_program": host_runner.PROGRAM,
    }
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as handle:
        json.dump(payload, handle)
        path = handle.name
    try:
        completed = subprocess.run(
            ["node", str(PYODIDE_DRIVER), path],
            text=True, capture_output=True, timeout=600, check=False, cwd=str(ROOT),
        )
    finally:
        os.unlink(path)
    if completed.returncode != 0:
        raise RuntimeError(f"pyodide driver failed for {case['name']}: {completed.stderr[-2000:]}")
    raw = json.loads(completed.stdout)
    if raw.get("harness_error"):
        raw["verdict"]["reason"] = f"harness error: {raw['harness_error']}"
        raw["rows"] = []
    return {
        "case": case["name"],
        "verdict": raw["verdict"],
        "runtime": raw["runtime"],
        "lockdown": raw.get("lockdown", {"leaked": []}),
        "rows": [
            {
                "old": canonical(row["container"]["old"]),
                "new": canonical(row["container"]["new"]),
                "engine_old": canonical(row["engine"]["old"]),
                "engine_new": canonical(row["engine"]["new"]),
            }
            for row in raw["rows"]
        ],
    }


# --------------------------------------------------------------------------
# Comparison


def compare_sides(cases, reference, pyodide, labels) -> dict[str, Any]:
    runtime_disagreements = []
    port_disagreements = []
    end_to_end = []
    verdict_disagreements = []
    verdict_rows = []

    for case in cases:
        name = case["name"]
        ref = reference[name]
        new = pyodide.get(name)
        ref_verdict = ref["verdict"].get("verdict")
        new_verdict = new["verdict"].get("verdict") if new else None
        verdict_rows.append({
            "case": name,
            "label": case["label"],
            "reference": ref_verdict,
            "pyodide": new_verdict,
            "agree": ref_verdict == new_verdict,
        })
        if new and ref_verdict != new_verdict:
            verdict_disagreements.append({
                "case": name,
                "label": case["label"],
                "reference": {key: ref["verdict"].get(key) for key in ("verdict", "inputs_tried", "smallest_differing_input", "reason")},
                "pyodide": {key: new["verdict"].get(key) for key in ("verdict", "inputs_tried", "smallest_differing_input", "reason")},
            })
        if not new or not new["rows"]:
            continue
        for index, args in enumerate(case["inputs"]):
            ref_row = ref["rows"][index]
            new_row = new["rows"][index]
            for side in ("old", "new"):
                if ref_row[side] != new_row[side]:
                    runtime_disagreements.append({
                        "case": name, "input": args, "side": side,
                        "host_container": ref_row[side],
                        "pyodide_container": new_row[side],
                    })
                if new_row[side] != new_row[f"engine_{side}"]:
                    port_disagreements.append({
                        "case": name, "input": args, "side": side,
                        "pyodide_container": new_row[side],
                        "pyodide_engine": new_row[f"engine_{side}"],
                    })
                if ref_row[side] != new_row[f"engine_{side}"]:
                    end_to_end.append({
                        "case": name, "input": args, "side": side,
                        "host_container": ref_row[side],
                        "pyodide_engine": new_row[f"engine_{side}"],
                    })

    def counts(key: str) -> dict[str, int]:
        values = [row[key] for row in verdict_rows]
        return {value: values.count(value) for value in sorted({value for value in values if value})}

    def score(implementation: str) -> dict[str, Any]:
        flagged = {row["case"] for row in verdict_rows if row[implementation] == "DIFFERENT"}
        missed = [row["case"] for row in verdict_rows if row["label"] not in (None, "no_change") and row["case"] not in flagged]
        false_alarms = [row["case"] for row in verdict_rows if row["label"] == "no_change" and row["case"] in flagged]
        return {"missed_differences": missed, "false_alarms": false_alarms}

    return {
        "verdicts": {
            "reference": counts("reference"),
            "pyodide": counts("pyodide"),
            "agree": sum(1 for row in verdict_rows if row["agree"]),
            "cases": len(verdict_rows),
        },
        "verdict_rows": verdict_rows,
        "verdict_disagreements": verdict_disagreements,
        "runtime_disagreements": runtime_disagreements,
        "port_disagreements": port_disagreements,
        "end_to_end_disagreements": end_to_end,
        "labels": {"reference": score("reference"), "pyodide": score("pyodide"), "available": labels},
        "evaluations": sum(len(case["inputs"]) * 2 for case in cases),
    }


# --------------------------------------------------------------------------
# Output


def markdown(result: dict[str, Any]) -> str:
    meta = result["meta"]
    verdicts = result["verdicts"]
    lines = [
        "# Pyodide port: differential report",
        "",
        f"Generated {meta['generated_at']} by `tools/run_differential.py`.",
        "",
        "## What was run",
        "",
        "| | Reference (shipped) | Prototype |",
        "| --- | --- | --- |",
        f"| Engine | `src/swc/compare.py` + Hypothesis | `web/py/swc_engine.py` (deterministic generator) |",
        f"| Execution | container program, host CPython | same program in Pyodide |",
        f"| Python | {meta['reference_python']} | {meta['pyodide_python']} |",
        f"| Isolation | none in this harness (Docker unavailable) | Pyodide + worker guard, no OS sandbox |",
        f"| Corpus | {meta['cases']} cases ({meta['pairs']} pairs, {meta['holdout']} holdout) | same |",
        f"| Inputs per case | {meta['inputs_per_case']} (case input + Phase 2 battery) | same |",
        f"| Evidence comparisons | {result['evaluations']} | — |",
        "",
        "Three separate comparisons, so a mismatch can be attributed:",
        "",
        "1. **runtime** — the identical container program on host CPython 3.11 vs Pyodide's CPython 3.12.",
        "2. **port** — container program vs `swc_engine.evaluate`, both inside Pyodide.",
        "3. **end-to-end** — container program on host vs `swc_engine.evaluate` in Pyodide.",
        "",
        "## Verdicts",
        "",
        "| Verdict | Reference | Prototype |",
        "| --- | --- | --- |",
    ]
    for verdict in ("DIFFERENT", "NO DIFFERENCE FOUND", "NOT TESTED"):
        lines.append(
            f"| {verdict} | {verdicts['reference'].get(verdict, 0)} | {verdicts['pyodide'].get(verdict, 0)} |"
        )
    lines += [
        "",
        f"Verdicts agree on **{verdicts['agree']}/{verdicts['cases']}** cases.",
        "",
        "## Disagreements",
        "",
        f"- runtime: **{len(result['runtime_disagreements'])}**",
        f"- port: **{len(result['port_disagreements'])}**",
        f"- end-to-end: **{len(result['end_to_end_disagreements'])}**",
        f"- verdict: **{len(result['verdict_disagreements'])}**",
        "",
    ]

    def table(title: str, rows: list[dict[str, Any]], left: str, right: str) -> None:
        lines.append(f"### {title} ({len(rows)})")
        lines.append("")
        if not rows:
            lines.append("None.")
            lines.append("")
            return
        lines.append("| case | input | side | " + left + " | " + right + " |")
        lines.append("| --- | --- | --- | --- | --- |")
        for row in rows:
            lines.append(
                f"| `{row['case']}` | `{json.dumps(row['input'])}` | {row['side']} | "
                f"`{_truncate(row[left])}` | `{_truncate(row[right])}` |"
            )
        lines.append("")

    table("Runtime differences (host CPython vs Pyodide)", result["runtime_disagreements"],
          "host_container", "pyodide_container")
    table("Port differences (container program vs engine, inside Pyodide)", result["port_disagreements"],
          "pyodide_container", "pyodide_engine")
    table("End-to-end differences (host container vs engine in Pyodide)", result["end_to_end_disagreements"],
          "host_container", "pyodide_engine")

    lines.append(f"### Verdict disagreements ({len(result['verdict_disagreements'])})")
    lines.append("")
    if not result["verdict_disagreements"]:
        lines.append("None.")
        lines.append("")
    else:
        lines.append("| case | label | reference | prototype |")
        lines.append("| --- | --- | --- | --- |")
        for row in result["verdict_disagreements"]:
            lines.append(
                f"| `{row['case']}` | {row['label'] or '—'} | "
                f"{row['reference']['verdict']} ({row['reference'].get('inputs_tried')} inputs"
                f"{', ' + json.dumps(row['reference']['smallest_differing_input']) if row['reference'].get('smallest_differing_input') else ''}"
                f"{', ' + row['reference']['reason'] if row['reference'].get('reason') else ''}) | "
                f"{row['pyodide']['verdict']} ({row['pyodide'].get('inputs_tried')} inputs"
                f"{', ' + json.dumps(row['pyodide']['smallest_differing_input']) if row['pyodide'].get('smallest_differing_input') else ''}"
                f"{', ' + row['pyodide']['reason'] if row['pyodide'].get('reason') else ''}) |"
            )
        lines.append("")

    lines += [
        "## Every case, both implementations",
        "",
        "| case | label | reference | prototype | agree |",
        "| --- | --- | --- | --- | --- |",
    ]
    for row in result["verdict_rows"]:
        lines.append(
            f"| `{row['case']}` | {row['label'] or '—'} | {row['reference'] or '—'} | "
            f"{row['pyodide'] or '—'} | {'yes' if row['agree'] else '**NO**'} |"
        )
    lines += [
        "",
        "## Labels (30 invented pairs, documented as unreliable)",
        "",
        "| | missed differences | false alarms |",
        "| --- | --- | --- |",
        f"| Reference | {_fmt_list(result['labels']['reference']['missed_differences'])} | {_fmt_list(result['labels']['reference']['false_alarms'])} |",
        f"| Prototype | {_fmt_list(result['labels']['pyodide']['missed_differences'])} | {_fmt_list(result['labels']['pyodide']['false_alarms'])} |",
        "",
        "These are not accuracy figures. The pairs are invented, two `no_change` labels are",
        "known to be wrong (see README), and the search settings were tuned after earlier",
        "scores were seen.",
        "",
        "## Sandbox lockdown during the corpus run",
        "",
        f"- Pyodide runs with the guard applied: **{meta['lockdown_runs']}** cases.",
        f"- Network probes that got through: **{meta['lockdown_leaks']}**.",
        "",
        "## Limits of this harness",
        "",
        "- Docker was not available, so the reference side is the container program on the",
        "  host interpreter. Container-level controls (read-only filesystem, 64 MiB memory,",
        "  32 processes, dropped capabilities) were therefore **not** exercised here. The",
        "  shipped project's own container tests still require Docker.",
        "- The two sides differ in interpreter version (3.11 vs 3.12), which the runtime",
        "  comparison isolates from port defects.",
        "- Hypothesis and the deterministic generator produce different candidate sets, so",
        "  verdict agreement is evidence about detection, not a proof of identical search.",
        "",
    ]
    return "\n".join(lines)


def _truncate(text: str, limit: int = 220) -> str:
    text = text.replace("|", "\\|")
    return text if len(text) <= limit else text[: limit - 1] + "…"


def _fmt_list(values: list[str]) -> str:
    return ", ".join(f"`{value}`" for value in values) if values else "none"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--no-pyodide", action="store_true", help="skip the Pyodide side")
    parser.add_argument("--jobs", type=int, default=3)
    args = parser.parse_args(argv)

    # Patch once, before the pool starts: assigning and restoring a module global
    # per case races between worker threads (it produced a spurious "Docker CLI is
    # unavailable" NOT TESTED in an earlier run).
    importlib.import_module("swc.compare").run_function = host_runner.run_function

    cases = load_cases()
    print(f"{len(cases)} cases, {len(cases[0]['inputs'])} inputs each", flush=True)

    reference: dict[str, Any] = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as pool:
        futures = {pool.submit(reference_case, case): case for case in cases}
        for done, future in enumerate(concurrent.futures.as_completed(futures), 1):
            case = futures[future]
            reference[case["name"]] = future.result()
            print(f"  reference {done}/{len(cases)}", flush=True)

    pyodide: dict[str, Any] = {}
    lockdown_runs = 0
    lockdown_leaks = 0
    if not args.no_pyodide:
        with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as pool:
            futures = {pool.submit(pyodide_case, case): case for case in cases}
            for done, future in enumerate(concurrent.futures.as_completed(futures), 1):
                case = futures[future]
                result = future.result()
                pyodide[case["name"]] = result
                lockdown_runs += 1
                lockdown_leaks += len(result["lockdown"]["leaked"])
                print(f"  pyodide {done}/{len(cases)} ({result['runtime']['python']})", flush=True)

    pairs = sum(1 for case in cases if case["group"] == "pairs")
    labels_available = any(case["label"] for case in cases)
    comparison = compare_sides(cases, reference, pyodide, labels_available)
    pyodide_pythons = sorted({row["runtime"]["python"] for row in pyodide.values()}) or ["not run"]

    result = {
        "meta": {
            "generated_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
            "reference_python": sys.version.split()[0],
            "pyodide_python": ", ".join(pyodide_pythons),
            "cases": len(cases),
            "pairs": pairs,
            "holdout": len(cases) - pairs,
            "inputs_per_case": len(cases[0]["inputs"]),
            "lockdown_runs": lockdown_runs,
            "lockdown_leaks": lockdown_leaks,
            "seed": SEED,
            "max_examples": MAX_EXAMPLES,
            "docker": False,
        },
        **comparison,
    }
    RESULTS.parent.mkdir(parents=True, exist_ok=True)
    RESULTS.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    REPORT.write_text(markdown(result), encoding="utf-8")

    print(json.dumps({
        "cases": len(cases),
        "verdicts_reference": result["verdicts"]["reference"],
        "verdicts_pyodide": result["verdicts"]["pyodide"],
        "verdict_agreement": f"{result['verdicts']['agree']}/{result['verdicts']['cases']}",
        "runtime_disagreements": len(result["runtime_disagreements"]),
        "port_disagreements": len(result["port_disagreements"]),
        "end_to_end_disagreements": len(result["end_to_end_disagreements"]),
        "verdict_disagreements": len(result["verdict_disagreements"]),
        "lockdown_leaks": lockdown_leaks,
        "report": str(REPORT.relative_to(ROOT)),
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

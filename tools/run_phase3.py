"""Evaluate LLM predictions on the pair corpus and retain raw provider output."""

from __future__ import annotations

import json
import statistics
import time
from pathlib import Path

from swc.predict import client_from_env, predict


ROOT = Path("data/pairs")
RAW_FILE = Path("data/phase3_raw.jsonl")
SUMMARY_FILE = Path("data/phase3_summary.json")
RUNS_PER_CASE = 3


def main() -> None:
    client = client_from_env()
    raw_lines = []
    durations = []
    costs = []
    predictions: dict[str, list[dict]] = {}

    for case in sorted(path for path in ROOT.iterdir() if path.is_dir()):
        old_source = (case / "old.py").read_text(encoding="utf-8")
        new_source = (case / "new.py").read_text(encoding="utf-8")
        metadata = json.loads((case / "meta.json").read_text(encoding="utf-8"))
        intent = metadata["intent"]
        predictions[case.name] = []
        for run_index in range(RUNS_PER_CASE):
            started = time.monotonic()
            result = predict(old_source, new_source, "f", intent, client=client)
            elapsed = time.monotonic() - started
            row = {"case": case.name, "run": run_index + 1, "elapsed_seconds": elapsed, **result}
            predictions[case.name].append(row)
            raw_lines.append(json.dumps(row, ensure_ascii=False))
            durations.append(elapsed)
            if result.get("cost_usd") is not None:
                costs.append(result["cost_usd"])

    RAW_FILE.write_text("\n".join(raw_lines) + "\n", encoding="utf-8")

    labels = {
        case.name: json.loads((case / "meta.json").read_text(encoding="utf-8"))["label"]
        for case in sorted(path for path in ROOT.iterdir() if path.is_dir())
    }
    rows = [row for group in predictions.values() for row in group]
    positive_predictions = [
        row for row in rows
        if row.get("prediction", {}).get("will_behaviour_change") is True
    ]
    predicted_positive = [row for row in positive_predictions if labels[row["case"]] != "no_change"]
    false_alarm = [row for row in positive_predictions if labels[row["case"]] == "no_change"]
    positive_total = sum(labels[row["case"]] != "no_change" for row in rows)
    negative_total = sum(labels[row["case"]] == "no_change" for row in rows)
    detection_rate = len(predicted_positive) / positive_total if positive_total else None
    false_alarm_rate = len(false_alarm) / negative_total if negative_total else None
    variation = {
        case: len({row["prediction"]["will_behaviour_change"] for row in group if row.get("prediction")}) > 1
        for case, group in predictions.items()
    }
    statuses = {status: sum(row["status"] == status for row in rows) for status in ("CONFIRMED", "WRONG", "NOT TESTED")}
    costs_complete = len(costs) == len(rows)
    summary = {
        "cases": len(predictions),
        "runs_per_case": RUNS_PER_CASE,
        "total_runs": len(rows),
        "status_counts": statuses,
        "detection_rate": detection_rate,
        "false_alarm_rate": false_alarm_rate,
        "case_run_variation_count": sum(variation.values()),
        "case_run_variation": variation,
        "mean_elapsed_seconds_per_run": statistics.mean(durations) if durations else None,
        "total_elapsed_seconds": sum(durations),
        "cost_usd": sum(costs) if costs_complete else None,
        "cost_note": None if costs_complete else "Provider did not report per-call cost for every run; cost is unknown.",
        "raw_responses_file": str(RAW_FILE),
    }
    SUMMARY_FILE.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    main()

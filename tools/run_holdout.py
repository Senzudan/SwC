"""Run one comparison per holdout case using Phase 2 comparison settings."""

from __future__ import annotations

import json
from pathlib import Path

from swc import compare


ROOT = Path("data/holdout")
RESULTS = Path("data/holdout_results.json")
SEED = 20250617
FIXED_INPUTS = [
    [], [None], [0], [-1], [1], [""], ["é"], ["🙂"], [1.0], [-0.0],
    [[]], [[0]], [[1, 1]], [[3, 1, 3]], [[-1, 0, 1]], [[10**30]],
    [10**30], [10**30 + 1], [2**60 + 1], [1.25], [1.236],
    ["Straße"], ["café"], ["   "], [[3, 1, 2]],
]


def main() -> None:
    cases = sorted(path for path in ROOT.iterdir() if path.is_dir())
    predictions = []
    for index, case in enumerate(cases):
        old = (case / "old.py").read_text(encoding="utf-8")
        new = (case / "new.py").read_text(encoding="utf-8")
        inputs = json.loads((case / "inputs.json").read_text(encoding="utf-8"))
        fixed_inputs = [inputs["args"], *FIXED_INPUTS]
        result = compare(
            old,
            new,
            inputs["function_name"],
            seed=SEED + index,
            max_examples=18,
            fixed_inputs=fixed_inputs,
        )
        predictions.append({"case": case.name, **result})

    metadata = {
        case.name: json.loads((case / "meta.json").read_text(encoding="utf-8"))
        for case in cases
    }
    labels_available = all("label" in item for item in metadata.values())
    predicted_different = {row["case"] for row in predictions if row["verdict"] == "DIFFERENT"}
    misses = None
    false_alarms = None
    label_counts = None
    if labels_available:
        labels = {name: item["label"] for name, item in metadata.items()}
        misses = [name for name, label in labels.items() if label != "no_change" and name not in predicted_different]
        false_alarms = [name for name, label in labels.items() if label == "no_change" and name in predicted_different]
        label_counts = {label: sum(value == label for value in labels.values()) for label in sorted(set(labels.values()))}
    summary = {
        "seed_base": SEED,
        "cases_run": len(predictions),
        "verdict_counts": {
            "DIFFERENT": sum(row["verdict"] == "DIFFERENT" for row in predictions),
            "NO DIFFERENCE FOUND": sum(row["verdict"] == "NO DIFFERENCE FOUND" for row in predictions),
            "NOT TESTED": sum(row["verdict"] == "NOT TESTED" for row in predictions),
        },
        "false_alarms": false_alarms,
        "misses": misses,
        "labels_available": labels_available,
        "label_counts": label_counts,
        "results_file": str(RESULTS),
        "cases": [{"case": row["case"], "verdict": row["verdict"], "inputs_tried": row.get("inputs_tried"), "smallest_differing_input": row.get("smallest_differing_input"), "reason": row.get("reason")} for row in predictions],
    }
    output = {
        "summary": {
            "cases_run": len(predictions),
            "run_once_per_case": True,
            "verdict_counts": summary["verdict_counts"],
            "misses_and_false_alarms": (
                {"misses": misses, "false_alarms": false_alarms}
                if labels_available
                else "Not scored: holdout meta.json files contain no labels."
            ),
            "all_cases_are_invented": True,
            "seed_base": SEED,
        },
        "predictions": predictions,
    }
    RESULTS.write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    main()

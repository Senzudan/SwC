"""Compare the 30-pair corpus, then score predictions against fixture labels.

This is not a clean blind evaluation: input-generation settings were changed
in response to earlier observed scores before this current run.
"""

from __future__ import annotations

import json
from pathlib import Path

from swc import compare


ROOT = Path("data/pairs")
RESULTS = Path("data/phase2_results.json")
SEED = 20250617
FIXED_INPUTS = [
    [], [None], [0], [-1], [1], [""], ["é"], ["🙂"], [1.0], [-0.0],
    [[]], [[0]], [[1, 1]], [[3, 1, 3]], [[-1, 0, 1]], [[10**30]],
    [10**30], [10**30 + 1], [2**60 + 1], [1.25], [1.236],
    ["Straße"], ["café"], ["   "], [[3, 1, 2]],
]


def main() -> None:
    pair_dirs = sorted(path for path in ROOT.iterdir() if path.is_dir())
    blind = []
    for index, case in enumerate(pair_dirs):
        # Keep labels out of input generation and predictions for each case.
        old_source = (case / "old.py").read_text(encoding="utf-8")
        new_source = (case / "new.py").read_text(encoding="utf-8")
        case_input = json.loads((case / "inputs.json").read_text(encoding="utf-8"))
        fixed_inputs = [case_input["args"], *FIXED_INPUTS]
        result = compare(
            old_source,
            new_source,
            case_input["function_name"],
            seed=SEED + index,
            max_examples=18,
            fixed_inputs=fixed_inputs,
        )
        blind.append({"case": case.name, **result})

    RESULTS.parent.mkdir(parents=True, exist_ok=True)
    RESULTS.write_text(json.dumps(blind, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    labels = {}
    for case in pair_dirs:
        metadata = json.loads((case / "meta.json").read_text(encoding="utf-8"))
        labels[case.name] = metadata["label"]

    different = {row["case"] for row in blind if row["verdict"] == "DIFFERENT"}
    not_tested = [row for row in blind if row["verdict"] == "NOT TESTED"]
    missed = [name for name, label in labels.items() if label != "no_change" and name not in different]
    false_alarms = [name for name, label in labels.items() if label == "no_change" and name in different]
    print(json.dumps({
        "seed_base": SEED,
        "pairs_run_blind": len(blind),
        "verdict_counts": {
            "DIFFERENT": sum(row["verdict"] == "DIFFERENT" for row in blind),
            "NO DIFFERENCE FOUND": sum(row["verdict"] == "NO DIFFERENCE FOUND" for row in blind),
            "NOT TESTED": len(not_tested),
        },
        "missed_differences": missed,
        "false_alarms": false_alarms,
        "not_tested": [{"case": row["case"], "reason": row.get("reason")} for row in not_tested],
        "results_file": str(RESULTS),
        "cases": [
            {
                "case": row["case"],
                "verdict": row["verdict"],
                "inputs_tried": row["inputs_tried"],
                "smallest_differing_input": row.get("smallest_differing_input"),
            }
            for row in blind
        ],
    }, ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    main()

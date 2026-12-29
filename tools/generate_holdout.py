"""Create the unopened, unscored Phase 3 holdout corpus."""

from __future__ import annotations

import json
from pathlib import Path

CASES = [
    ("case_01", "Map entries to lowercase string keys.", ["A"], "def f(text):\n    return text.lower()\n", "def f(text):\n    return text.casefold()\n"),
    ("case_02", "Return the first item, using None for an empty sequence.", [[]], "def f(items):\n    return items[0]\n", "def f(items):\n    return items[0] if items else None\n"),
    ("case_03", "Clamp a measurement to the inclusive zero-to-one interval.", [-0.25], "def f(value):\n    return value\n", "def f(value):\n    return min(1.0, max(0.0, value))\n"),
    ("case_04", "Make a shallow copy before sorting so the caller list stays unchanged.", [[3, 1]], "def f(items):\n    items.sort()\n    return items\n", "def f(items):\n    return sorted(items)\n"),
    ("case_05", "Treat a missing optional count as zero.", [None], "def f(count):\n    return count + 1\n", "def f(count):\n    return (count or 0) + 1\n"),
    ("case_06", "Remove only ASCII spaces from both ends.", ["\t x \n"], "def f(text):\n    return text.strip()\n", "def f(text):\n    return text.strip(' ')\n"),
    ("case_07", "Return an exact average without rounding.", [[2, 3]], "def f(values):\n    return round(sum(values) / len(values), 1)\n", "def f(values):\n    return sum(values) / len(values)\n"),
    ("case_08", "Keep each distinct integer once and preserve first appearance.", [[2, 2, 1]], "def f(values):\n    return list(dict.fromkeys(values))\n", "def f(values):\n    return sorted(set(values))\n"),
    ("case_09", "Return the integer quotient rounded down.", [-5, 2], "def f(a, b):\n    return int(a / b)\n", "def f(a, b):\n    return a // b\n"),
    ("case_10", "Avoid changing the caller's dictionary while adding a default key.", [{"x": 1}], "def f(data):\n    data.setdefault('mode', 'safe')\n    return data\n", "def f(data):\n    result = dict(data)\n    result.setdefault('mode', 'safe')\n    return result\n"),
]


def main() -> None:
    root = Path("data/holdout")
    for name, intent, args, old, new in CASES:
        case = root / name
        case.mkdir(parents=True, exist_ok=True)
        (case / "old.py").write_text(old, encoding="utf-8")
        (case / "new.py").write_text(new, encoding="utf-8")
        (case / "inputs.json").write_text(
            json.dumps({"function_name": "f", "args": args}, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        (case / "meta.json").write_text(
            json.dumps({"source": "invented", "intent": intent}, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
    print(json.dumps({"holdout_created": len(CASES), "compared": False}))


if __name__ == "__main__":
    main()

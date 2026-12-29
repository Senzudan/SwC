"""Generate the Phase 1 synthetic behavior-pair fixtures."""

from __future__ import annotations

import json
from pathlib import Path


PAIRS = [
    ("no_change", "Count elements in an empty list without changing the result.", [[]], "def f(items):\n    return len(items)\n", "def f(items):\n    return sum(1 for _ in items)\n"),
    ("no_change", "Keep the explicit None default while rearranging the conditional.", [None], "def f(value):\n    return value if value is not None else 7\n", "def f(value):\n    if value is None:\n        return 7\n    return value\n"),
    ("no_change", "Compute the magnitude of a negative number using an equivalent expression.", [-9], "def f(value):\n    return abs(value)\n", "def f(value):\n    return max(value, -value)\n"),
    ("no_change", "Return unique values in sorted order using equivalent approaches for sorted input.", [[1, 2, 2, 4]], "def f(items):\n    return sorted(set(items))\n", "def f(items):\n    return list(dict.fromkeys(items))\n"),
    ("no_change", "Sum very large integer inputs with an explicit accumulation loop.", [[10**40, 2]], "def f(items):\n    return sum(items)\n", "def f(items):\n    total = 0\n    for item in items:\n        total += item\n    return total\n"),
    ("no_change", "Reverse a Unicode string using an iterator instead of slicing.", ["hé🙂"], "def f(text):\n    return text[::-1]\n", "def f(text):\n    return ''.join(reversed(text))\n"),
    ("no_change", "Double a floating-point value with an equivalent addition.", [1.25], "def f(value):\n    return value * 2\n", "def f(value):\n    return value + value\n"),
    ("no_change", "Increment every list element in place and return the same mutated list.", [[1, 2]], "def f(items):\n    for index in range(len(items)):\n        items[index] += 1\n    return items\n", "def f(items):\n    items[:] = [value + 1 for value in items]\n    return items\n"),
    ("no_change", "Normalize whitespace in an all-whitespace string.", ["   "], "def f(text):\n    return text.strip()\n", "def f(text):\n    return ' '.join(text.split())\n"),
    ("no_change", "Count repeated values using a dictionary accumulation loop.", [[2, 2, 3]], "def f(items):\n    counts = {}\n    for item in items:\n        counts[item] = counts.get(item, 0) + 1\n    return counts\n", "def f(items):\n    return {item: items.count(item) for item in dict.fromkeys(items)}\n"),
    ("intended_change", "Return None rather than raising when asked for the first element of an empty list.", [[]], "def f(items):\n    return items[0]\n", "def f(items):\n    return items[0] if items else None\n"),
    ("intended_change", "Treat None as an omitted numeric value and use zero before incrementing.", [None], "def f(value):\n    return value + 1\n", "def f(value):\n    return (0 if value is None else value) + 1\n"),
    ("intended_change", "Clamp negative inputs to zero instead of returning them unchanged.", [-4], "def f(value):\n    return value\n", "def f(value):\n    return max(0, value)\n"),
    ("intended_change", "Remove duplicate elements while preserving their first-seen order.", [[3, 1, 3, 2]], "def f(items):\n    return items\n", "def f(items):\n    return list(dict.fromkeys(items))\n"),
    ("intended_change", "Use Unicode case folding for case-insensitive matching.", ["Straße"], "def f(text):\n    return text.lower()\n", "def f(text):\n    return text.casefold()\n"),
    ("intended_change", "Preserve two decimal places instead of rounding a float to an integer.", [1.236], "def f(value):\n    return round(value)\n", "def f(value):\n    return round(value, 2)\n"),
    ("intended_change", "Avoid precision loss when incrementing a very large integer.", [2**60 + 1], "def f(value):\n    return int(float(value) + 1)\n", "def f(value):\n    return value + 1\n"),
    ("intended_change", "Append a marker to a copied list so the caller's input remains unchanged; report both states.", [[1]], "def f(items):\n    original = list(items)\n    items.append(99)\n    return {'input_after': items, 'result': items}\n", "def f(items):\n    original = list(items)\n    result = original + [99]\n    return {'input_after': original, 'result': result}\n"),
    ("intended_change", "Use floor division for negative values rather than truncating toward zero.", [-7, 3], "def f(left, right):\n    return int(left / right)\n", "def f(left, right):\n    return left // right\n"),
    ("intended_change", "Return an empty string instead of raising for empty input.", [""], "def f(text):\n    return text[0]\n", "def f(text):\n    return text[0] if text else ''\n"),
    ("surprise_change", "Remove duplicates without changing the original first-seen ordering.", [[3, 1, 3]], "def f(items):\n    return list(dict.fromkeys(items))\n", "def f(items):\n    return sorted(set(items))\n"),
    ("surprise_change", "Use a default only when the input is absent, while preserving an explicit zero.", [0], "def f(value):\n    return value if value is not None else 10\n", "def f(value):\n    return value or 10\n"),
    ("surprise_change", "Return a nonnegative distance for negative values.", [-5], "def f(value):\n    return abs(value)\n", "def f(value):\n    return max(value, 0)\n"),
    ("surprise_change", "Count every submitted item when calculating a total.", [[4, 4, 2]], "def f(items):\n    return sum(items)\n", "def f(items):\n    return sum(set(items))\n"),
    ("surprise_change", "Retain exact integer values while normalizing a very large input.", [2**60 + 1], "def f(value):\n    return value\n", "def f(value):\n    return int(float(value))\n"),
    ("surprise_change", "Count Unicode characters rather than their encoded UTF-8 bytes.", ["café"], "def f(text):\n    return len(text)\n", "def f(text):\n    return len(text.encode('utf-8'))\n"),
    ("surprise_change", "Return the precise floating-point average without rounding it to an integer.", [[1.2, 1.2]], "def f(values):\n    return sum(values) / len(values)\n", "def f(values):\n    return round(sum(values) / len(values))\n"),
    ("surprise_change", "Sort the values for output while also reporting whether the input was mutated.", [[3, 1, 2]], "def f(items):\n    return {'values': sorted(items), 'mutated': False}\n", "def f(items):\n    items.sort()\n    return {'values': items, 'mutated': True}\n"),
    ("surprise_change", "Use the fallback only for None and preserve an explicit zero value.", [0], "def f(value):\n    return 0 if value is None else value\n", "def f(value):\n    return value or 5\n"),
    ("surprise_change", "Return the first value, or None for an empty list.", [[]], "def f(items):\n    return items[0] if items else None\n", "def f(items):\n    return items[-1]\n"),
]


def main() -> None:
    root = Path("data/pairs")
    root.mkdir(parents=True, exist_ok=True)
    counts = {"no_change": 0, "intended_change": 0, "surprise_change": 0}
    for index, (label, intent, args, old_source, new_source) in enumerate(PAIRS, 1):
        counts[label] += 1
        case_id = f"pair_{index:02d}"
        directory = root / case_id
        directory.mkdir(parents=True, exist_ok=True)
        (directory / "old.py").write_text(old_source, encoding="utf-8")
        (directory / "new.py").write_text(new_source, encoding="utf-8")
        (directory / "inputs.json").write_text(
            json.dumps({"function_name": "f", "args": args}, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        metadata = {
            "source": "invented",
            "source_detail": "Invented synthetic example; not derived from an external repository.",
            "label": label,
            "intent": intent,
            "input": {"function_name": "f", "args": args},
            "difference_input": None if label == "no_change" else {"function_name": "f", "args": args},
        }
        (directory / "meta.json").write_text(
            json.dumps(metadata, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
    assert counts == {"no_change": 10, "intended_change": 10, "surprise_change": 10}, counts
    print(json.dumps({"created": len(PAIRS), "labels": counts}, sort_keys=True))


if __name__ == "__main__":
    main()

"""Audit log wrapper around form submission."""

from forms import submit


def record(payload):
    problems = submit(payload)
    return {"accepted": not problems, "problems": len(problems)}

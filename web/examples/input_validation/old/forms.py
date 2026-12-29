"""Form submission."""

from fields import validate_field
from messages import error_text


def submit(payload):
    problems = []
    for name, value in sorted(payload.items()):
        if not validate_field(name, value):
            problems.append(error_text(name))
    return problems

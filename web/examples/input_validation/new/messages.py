"""Human-readable text for a rejected field."""

TEXTS = {"email": "email looks wrong", "name": "name looks wrong"}


def error_text(field):
    return TEXTS.get(field, f"{field} is invalid")

"""Field validators."""


def is_valid_email(value):
    return isinstance(value, str) and "@" in value


def is_valid_name(value):
    return isinstance(value, str) and len(value.strip()) > 0

"""Field validators."""


def is_valid_email(value):
    if not isinstance(value, str) or "@" not in value:
        return False
    return "." in value.split("@")[-1]


def is_valid_name(value):
    return isinstance(value, str) and len(value.strip()) > 0

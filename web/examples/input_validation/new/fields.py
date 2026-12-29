"""Turns a field name into the validator for that field."""

import validators


def validate_field(name, value):
    checker = getattr(validators, "is_valid_" + name)
    return bool(checker(value))

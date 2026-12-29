"""Named wrappers around the date formatter."""

from dates import format_date


def short_date(when):
    return format_date(when, "short")


def long_date(when):
    return format_date(when, "long")

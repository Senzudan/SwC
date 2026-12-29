"""Month headers in the calendar list."""

from formatters import short_date


def month_header(when):
    return short_date(when).upper()

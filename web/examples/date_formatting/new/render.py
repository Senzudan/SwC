"""Rendering that picks a formatter by name."""

from formatters import long_date, short_date

FORMATTERS = {"short": short_date, "long": long_date}


def render_event(event):
    formatter = FORMATTERS[event["style"]]
    return f"{event['title']}: {formatter(event['when'])}"

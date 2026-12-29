"""Reminder emails."""

from render import render_event


def reminder(event):
    return f"Reminder - {render_event(event)}"

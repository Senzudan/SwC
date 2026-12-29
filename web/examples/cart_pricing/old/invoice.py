"""Invoice summary shown to the customer."""

from badge import discount_badge
from cart import checkout_total
from formatting import money


def invoice_total(lines):
    return money(checkout_total(lines))


def invoice_summary(lines):
    return f"{invoice_total(lines)} ({discount_badge(lines)})"

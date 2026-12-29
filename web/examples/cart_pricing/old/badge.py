"""The little word next to the total."""

from pricing import discount_for


def discount_badge(lines):
    total = sum(price * quantity for price, quantity in lines)
    if discount_for(total) > 0:
        return "discount"
    return "none"

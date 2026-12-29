"""Discount rules."""


def discount_for(total):
    if total >= 200:
        return round(total * 0.12, 2)
    return 0.0

"""Cart totals."""

from pricing import discount_for


def subtotal(lines):
    return sum(price * quantity for price, quantity in lines)


def checkout_total(lines):
    total = subtotal(lines)
    return round(total - discount_for(total), 2)

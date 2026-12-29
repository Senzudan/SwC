"""Currency formatting for anything that prints a total."""


def money(amount):
    return f"${amount:,.2f}"

"""Date formatting."""

MONTH_NAMES = {
    1: "Jan", 2: "Feb", 3: "Mar", 4: "Apr", 5: "May", 6: "Jun",
    7: "Jul", 8: "Aug", 9: "Sep", 10: "Oct", 11: "Nov", 12: "Dec",
}


def format_date(when, style="short"):
    if style == "short":
        return f"{when['year']}-{when['month']:02d}-{when['day']:02d}"
    return f"{when['day']}/{when['month']}/{when['year']}"

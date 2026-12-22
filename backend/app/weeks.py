"""The single definition of a week, shared by import, features and API."""


def week_of(day: int) -> int:
    """Week 1 covers days 0-6. Everything before the course start is week 0."""
    return day // 7 + 1 if day >= 0 else 0


def cutoff_day(week: int) -> int:
    """Last day whose events may be used at the end of the given week."""
    return 7 * week - 1

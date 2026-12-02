"""Parsing of grades typed by students (comma decimals accepted)."""


def parse_grade(subject: str, value) -> float:
    """Return the grade as a float; ValueError (with a readable message) if it is not a finite number."""
    if isinstance(value, bool):
        raise ValueError(f"grade '{subject}' is not a number")
    if isinstance(value, str):
        value = value.strip().replace(",", ".")
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"grade '{subject}' is not a number: {value!r}") from None
    if number != number or number in (float("inf"), float("-inf")):
        raise ValueError(f"grade '{subject}' is not a valid number")
    return number

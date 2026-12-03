"""Parsing of the orientation rank typed by students ("1234" or "1 234")."""
import re

_DIGITS = re.compile(r"\d+")


def parse_rank(value) -> int:
    """Return the rank as an int >= 1; ValueError if it is not a whole number of at least 1."""
    if isinstance(value, bool):
        raise ValueError("rank is not a whole number")
    if isinstance(value, int):
        number = value
    elif isinstance(value, str):
        cleaned = re.sub(r"[\s  ]+", "", value)
        if not _DIGITS.fullmatch(cleaned):
            raise ValueError(f"rank is not a whole number: {value!r}")
        number = int(cleaned)
    else:
        raise ValueError(f"rank is not a whole number: {value!r}")
    if number < 1:
        raise ValueError("rank must be at least 1")
    return number

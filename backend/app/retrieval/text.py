"""Text normalization shared by catalog search and document retrieval."""
import re
import unicodedata

_ARABIC_MARKS = re.compile("[ً-ْٰـ]")  # harakat, dagger alef, tatweel
_LETTER_MAP = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ة": "ه", "ى": "ي"})


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.lower())  # first: folds presentation forms
    text = _ARABIC_MARKS.sub("", text).translate(_LETTER_MAP)
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    return " ".join(text.split())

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


def _pieces(text: str, limit: int) -> list[str]:
    """Paragraphs; any paragraph longer than limit is cut on word boundaries."""
    out = []
    for para in re.split(r"\n\s*\n", text):
        para = " ".join(para.split())
        while len(para) > limit:
            cut = para.rfind(" ", 0, limit + 1)
            if cut <= 0:  # a single word longer than the limit: keep it whole
                cut = para.find(" ")
                if cut == -1:
                    break
            out.append(para[:cut])
            para = para[cut:].lstrip()
        if para:
            out.append(para)
    return out


def _tail(text: str, budget: int) -> str:
    """The last <= budget chars of text, starting at a word boundary."""
    if budget <= 0:
        return ""
    if len(text) <= budget:
        return text
    tail = text[-budget:]
    if not text[-budget - 1].isspace():  # cut landed mid-word: drop the partial word
        tail = tail.partition(" ")[2]
    return tail.strip()


def chunk(text: str, max_chars: int = 1200, overlap: int = 200) -> list[str]:
    """Pack paragraphs into chunks of at most max_chars (a single word longer than
    that stays whole). Each chunk after the first begins with the last <= overlap
    chars of its predecessor, cut at a word boundary."""
    overlap = max(0, min(overlap, max_chars // 2))
    chunks: list[str] = []
    current = ""
    for piece in _pieces(text, max_chars - overlap - 2):
        if current and len(current) + 2 + len(piece) > max_chars:
            chunks.append(current)
            current = _tail(current, min(overlap, max_chars - 2 - len(piece)))
        current = f"{current}\n\n{piece}" if current else piece
    if current and not (chunks and chunks[-1] == current):
        chunks.append(current)
    return chunks

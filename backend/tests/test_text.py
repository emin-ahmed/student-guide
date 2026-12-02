from app.retrieval.text import chunk, normalize


def test_normalize_arabic():
    assert normalize("التَّسْجِيلُ فى الجامعة") == normalize("التسجيل في الجامعه")


def test_normalize_french():
    assert normalize("Inscription  Écoles") == "inscription ecoles"


def test_normalize_presentation_forms():
    assert normalize("ﺓ") == normalize("ة") == normalize("ه")
    assert normalize("ﻯ") == normalize("ى") == normalize("ي")


def test_chunk_limits():
    words = [f"mot{i}" for i in range(1000)]
    text = " ".join(words)[:5000]
    text = text[: text.rindex(" ")]
    chunks = chunk(text)
    assert len(chunks) > 1
    assert all(len(c) <= 1200 for c in chunks)
    vocab = set(text.split())
    for c in chunks:  # no chunk starts or ends mid-word
        assert c.split()[0] in vocab and c.split()[-1] in vocab
    for a, b in zip(chunks, chunks[1:]):
        tail = a[-200:]
        assert b.split()[0] in tail.split(), "consecutive chunks must overlap"
        assert a.split()[-1] in b.split()[:60]


def test_chunk_paragraphs_and_short_text():
    assert chunk("") == []
    assert chunk("bonjour le monde") == ["bonjour le monde"]
    paras = "\n\n".join(["a" * 500, "b" * 500, "c" * 500])
    chunks = chunk(paras, max_chars=1200, overlap=100)
    assert chunks[0].startswith("a") and "c" * 500 in chunks[-1]
    assert chunk("x" * 3000, max_chars=1000, overlap=100)  # one oversize word does not hang

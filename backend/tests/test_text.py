from app.retrieval.text import normalize


def test_normalize_arabic():
    assert normalize("التَّسْجِيلُ فى الجامعة") == normalize("التسجيل في الجامعه")


def test_normalize_french():
    assert normalize("Inscription  Écoles") == "inscription ecoles"

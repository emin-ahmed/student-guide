from app.retrieval.text import normalize


def test_normalize_arabic():
    assert normalize("التَّسْجِيلُ فى الجامعة") == normalize("التسجيل في الجامعه")


def test_normalize_french():
    assert normalize("Inscription  Écoles") == "inscription ecoles"


def test_normalize_presentation_forms():
    assert normalize("ﺓ") == normalize("ة") == normalize("ه")
    assert normalize("ﻯ") == normalize("ى") == normalize("ي")

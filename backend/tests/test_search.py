import csv

from app.db.models import Institution
from app.retrieval.ingest import ingest_documents
from app.retrieval.search import query_tokens, search

HEADER = ["file", "title", "institution_code", "language", "source_url", "verified_on", "status", "basis"]

DOCS = [
    # file, text, institution, status
    ("supnum.txt", "SupNum frais de scolarité : 50000 MRU par an.", "SUPNUM", "official"),
    ("fr.txt", "Inscription à l'université : acte de naissance et baccalauréat.", "USTM", "official"),
    ("ar.txt", "التسجيل في الجامعة يتطلب شهادة الباكالوريا.", "", "estimate"),
    ("bourse.txt", "Demande de bourse : formulaire disponible au service social.", "USTM", "official"),
]


def build(tmp_path, db, embedder, docs=DOCS):
    db.add_all([Institution(code="SUPNUM", name_fr="SupNum", status="official"),
                Institution(code="USTM", name_fr="Université", status="official")])
    db.commit()
    rows = []
    for name, text, inst, status in docs:
        (tmp_path / name).write_text(text, encoding="utf-8")
        basis = "non officiel" if status == "estimate" else ""
        rows.append([name, f"Doc {name}", inst, "fr", f"https://example.org/{name}", "2026-11-01", status, basis])
    with (tmp_path / "sources.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(HEADER)
        w.writerows(rows)
    report = ingest_documents(db, tmp_path, embedder)
    assert report.errors == []


def test_keyword_hit_on_acronym(db, tmp_path, fake_embedder):
    build(tmp_path, db, fake_embedder)
    hits = search(db, "SupNum frais", fake_embedder)
    assert "SupNum" in hits[0].text
    assert hits[0].document_title == "Doc supnum.txt" and hits[0].institution_code == "SUPNUM"
    assert hits[0].status == "official" and hits[0].source_url == "https://example.org/supnum.txt"
    assert [h.score for h in hits] == sorted((h.score for h in hits), reverse=True)


def test_arabic_variant_query(db, tmp_path, fake_embedder):
    build(tmp_path, db, fake_embedder)
    hits = search(db, "التسجيل فى الجامعه", fake_embedder)
    assert "التسجيل في الجامعة" in hits[0].text
    assert hits[0].status == "estimate" and hits[0].institution_code is None


def test_draft_documents_excluded(db, tmp_path, fake_embedder):
    build(tmp_path, db, fake_embedder, DOCS + [("draft.txt", "SupNum frais secrets brouillon.", "SUPNUM", "draft")])
    hits = search(db, "SupNum frais", fake_embedder, k=20)
    assert hits and all("brouillon" not in h.text and h.status != "draft" for h in hits)


def test_draft_institution_excluded(db, tmp_path, fake_embedder):
    build(tmp_path, db, fake_embedder)
    db.add(Institution(code="HID", name_fr="Caché", status="draft"))
    db.commit()
    build_docs = [("hid.txt", "Caché frais invisibles.", "HID", "official")]
    # second batch into a fresh folder
    sub = tmp_path / "sub"
    sub.mkdir()
    with (sub / "sources.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(HEADER)
        w.writerow(["hid.txt", "Doc hid", "HID", "fr", "https://example.org/h", "2026-11-01", "official", ""])
    (sub / "hid.txt").write_text(build_docs[0][1], encoding="utf-8")
    assert ingest_documents(db, sub, fake_embedder).errors == []
    assert all("invisibles" not in h.text for h in search(db, "frais invisibles", fake_embedder, k=20))


def test_institution_filter(db, tmp_path, fake_embedder):
    build(tmp_path, db, fake_embedder)
    hits = search(db, "inscription frais bourse", fake_embedder, k=20, institution_code="USTM")
    assert hits and {h.institution_code for h in hits} == {"USTM"}


def test_empty_query_returns_empty(db, fake_embedder, monkeypatch):
    class Boom:
        def embed(self, texts):
            raise AssertionError("embedder must not be called")
    assert search(db, "", Boom()) == []
    assert search(db, "  \n ", Boom()) == []


def test_k_limits_results(db, tmp_path, fake_embedder):
    build(tmp_path, db, fake_embedder)
    assert len(search(db, "frais", fake_embedder, k=2)) == 2


NL_DOCS = DOCS + [
    ("ar2.txt", "رسوم التسجيل السنوية في الجامعة 20000 أوقية للطالب.", "", "official"),
    ("ar3.txt", "مواعيد الامتحانات تعلن في نهاية الفصل الدراسي.", "", "official"),
    ("fr2.txt", "Calendrier des examens et des vacances universitaires cette année.", "USTM", "official"),
]


def test_french_sentence_query(db, tmp_path, fake_embedder):
    build(tmp_path, db, fake_embedder, NL_DOCS)
    hits = search(db, "Comment s'inscrire à SupNum cette année ?", fake_embedder)
    assert "SupNum" in hits[0].text


def test_arabic_sentence_query(db, tmp_path, fake_embedder):
    build(tmp_path, db, fake_embedder, NL_DOCS)
    hits = search(db, "ما هي رسوم التسجيل في الجامعة؟", fake_embedder)
    assert "رسوم التسجيل" in hits[0].text


def test_query_tokens():
    assert query_tokens("Comment s'inscrire à SupNum ?") == ["inscrire", "supnum"]
    assert query_tokens("ما هي رسوم التسجيل في الجامعة؟") == ["رسوم", "التسجيل", "الجامعه"]
    assert query_tokens("le la de ? a") == []

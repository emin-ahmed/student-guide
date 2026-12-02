import csv
from datetime import date

import pytest
from pypdf import PdfWriter
from sqlalchemy import func, select

from app.db.models import Chunk, Document, Institution
from app.retrieval.ingest import ingest_documents

HEADER = ["file", "title", "institution_code", "language", "source_url", "verified_on", "status", "basis"]


def write_sources(folder, rows):
    with (folder / "sources.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(HEADER)
        w.writerows(rows)


@pytest.fixture
def folder(tmp_path, db):
    db.add(Institution(code="USTM", name_fr="Université", status="official"))
    db.commit()
    (tmp_path / "guide.txt").write_text("Inscription à l'université.\n\nPièces à fournir : acte de naissance.", encoding="utf-8")
    (tmp_path / "page.html").write_text(
        "<html><head><style>p{}</style><script>var x=1;</script></head>"
        "<body><h1>التسجيل</h1><p>آخر أجل للتسجيل في شتنبر</p></body></html>", encoding="utf-8")
    write_sources(tmp_path, [
        ["guide.txt", "Guide inscription", "USTM", "fr", "https://example.org/guide", "2026-11-01", "official", ""],
        ["page.html", "صفحة التسجيل", "", "ar", "https://example.org/page", "2026-11-02", "estimate", "page web non officielle"],
    ])
    return tmp_path


def test_ingest_txt_and_html(db, folder, fake_embedder):
    report = ingest_documents(db, folder, fake_embedder)
    assert (report.ingested, report.skipped, report.errors) == (2, 0, [])
    doc = db.scalar(select(Document).where(Document.file == "guide.txt"))
    assert doc.title == "Guide inscription" and doc.language == "fr"
    assert doc.status == "official" and doc.source_url == "https://example.org/guide"
    assert doc.verified_on == date(2026, 11, 1)
    assert doc.institution_id == db.scalar(select(Institution.id).where(Institution.code == "USTM"))
    html_doc = db.scalar(select(Document).where(Document.file == "page.html"))
    assert html_doc.status == "estimate" and html_doc.institution_id is None
    chunks = db.scalars(select(Chunk).where(Chunk.document_id == html_doc.id)).all()
    assert chunks and all(len(c.embedding) == 1024 for c in chunks)
    assert "التسجيل" in chunks[0].content and "var x" not in chunks[0].content
    assert "اخر اجل" in chunks[0].content_norm  # normalized (alef-hamza folded)


def test_ingest_skips_duplicates(db, folder, fake_embedder):
    ingest_documents(db, folder, fake_embedder)
    report = ingest_documents(db, folder, fake_embedder)
    assert (report.ingested, report.skipped, report.errors) == (0, 2, [])
    assert db.scalar(select(func.count()).select_from(Document)) == 2


def test_ingest_scanned_pdf_reported(db, tmp_path, fake_embedder):
    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    with (tmp_path / "scan.pdf").open("wb") as fh:
        writer.write(fh)
    (tmp_path / "ok.txt").write_text("contenu valide", encoding="utf-8")
    write_sources(tmp_path, [
        ["scan.pdf", "Scan", "", "fr", "https://example.org/s", "2026-11-01", "official", ""],
        ["ok.txt", "Ok", "", "fr", "https://example.org/o", "2026-11-01", "official", ""],
    ])
    report = ingest_documents(db, tmp_path, fake_embedder)
    assert len(report.errors) == 1 and "no text layer" in report.errors[0] and "scan.pdf" in report.errors[0]
    assert report.ingested == 1  # the other document still ingests
    assert db.scalar(select(func.count()).select_from(Document)) == 1


def test_ingest_row_errors_are_all_or_nothing(db, tmp_path, fake_embedder):
    (tmp_path / "a.txt").write_text("alpha", encoding="utf-8")
    (tmp_path / "b.txt").write_text("beta", encoding="utf-8")
    write_sources(tmp_path, [
        ["a.txt", "A", "NOPE", "fr", "", "", "official", ""],       # unknown institution
        ["missing.txt", "M", "", "fr", "", "", "official", ""],      # missing file
        ["b.txt", "B", "", "fr", "", "", "estimate", ""],            # estimate without basis
    ])
    report = ingest_documents(db, tmp_path, fake_embedder)
    assert report.ingested == 0 and len(report.errors) == 3
    assert any("sources.csv:2" in e and "NOPE" in e for e in report.errors)
    assert any("missing.txt" in e for e in report.errors)
    assert any("sources.csv:4" in e and "basis" in e for e in report.errors)
    assert db.scalar(select(func.count()).select_from(Document)) == 0


def test_ingest_missing_sources_csv(db, tmp_path, fake_embedder):
    report = ingest_documents(db, tmp_path, fake_embedder)
    assert report.ingested == 0 and "sources.csv" in report.errors[0]

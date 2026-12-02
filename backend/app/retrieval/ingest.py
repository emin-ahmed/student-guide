"""Documents -> chunks with embeddings. Usage: python -m app.retrieval.ingest <folder>

<folder>/sources.csv columns: file,title,institution_code,language,source_url,verified_on,status,basis.
Each document is ingested all-or-nothing; a failing document is reported and the rest continue.
A file whose sha256 is already stored is skipped.
"""
import csv
import hashlib
import sys
from dataclasses import dataclass, field
from pathlib import Path

from bs4 import BeautifulSoup
from pypdf import PdfReader
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.catalog.importer import RowError, _fact, _required, _text
from app.db.models import Chunk, Document, Institution
from app.retrieval.embed import Embedder
from app.retrieval.text import chunk, normalize

BATCH = 32


@dataclass
class IngestReport:
    ingested: int = 0
    skipped: int = 0
    errors: list[str] = field(default_factory=list)


def extract_text(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        text = "\n\n".join(page.extract_text() or "" for page in PdfReader(path).pages)
        if not text.strip():
            raise RowError("no text layer (scanned?)")
        return text
    if suffix in (".txt", ".md"):
        return path.read_text(encoding="utf-8-sig")
    if suffix in (".html", ".htm"):
        soup = BeautifulSoup(path.read_text(encoding="utf-8-sig"), "html.parser")
        for tag in soup(["script", "style"]):
            tag.decompose()
        return soup.get_text("\n")
    raise RowError(f"unsupported file type {suffix!r}")


def _ingest_one(session: Session, folder: Path, row: dict, embedder: Embedder) -> bool:
    """Returns True if ingested, False if skipped (already stored)."""
    name = _required(row, "file")
    path = folder / name
    if not path.is_file():
        raise RowError(f"file not found: {name}")
    fact = _fact(row)
    code = _text(row, "institution_code")
    institution_id = None
    if code:
        institution_id = session.scalar(select(Institution.id).where(Institution.code == code))
        if institution_id is None:
            raise RowError(f"unknown institution code {code!r}")
    sha = hashlib.sha256(path.read_bytes()).hexdigest()
    if session.scalar(select(Document.id).where(Document.sha256 == sha)) is not None:
        return False
    pieces = chunk(extract_text(path))
    if not pieces:
        raise RowError("no text found")
    vectors: list[list[float]] = []
    for i in range(0, len(pieces), BATCH):
        vectors.extend(embedder.embed(pieces[i:i + BATCH]))
    doc = Document(sha256=sha, file=name, title=_text(row, "title"), language=_text(row, "language"),
                   institution_id=institution_id, **fact)
    session.add(doc)
    session.flush()
    session.add_all(Chunk(document_id=doc.id, ordinal=i, content=p, content_norm=normalize(p), embedding=v)
                    for i, (p, v) in enumerate(zip(pieces, vectors)))
    session.flush()
    return True


def ingest_documents(session: Session, folder: Path, embedder: Embedder) -> IngestReport:
    folder = Path(folder)
    report = IngestReport()
    sources = folder / "sources.csv"
    if not sources.is_file():
        report.errors.append(f"{sources}: sources.csv not found")
        return report
    with sources.open(newline="", encoding="utf-8-sig") as fh:
        reader = csv.DictReader(fh)
        for row in reader:
            where = f"sources.csv:{reader.line_num}"
            try:
                with session.begin_nested():  # savepoint: a failing document leaves nothing behind
                    stored = _ingest_one(session, folder, row, embedder)
                report.ingested += stored
                report.skipped += not stored
            except RowError as exc:
                report.errors.append(f"{where} ({row.get('file')}): {exc}")
            except Exception as exc:
                report.errors.append(f"{where} ({row.get('file')}): {type(exc).__name__}: {exc}")
    session.commit()
    return report


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1:
        print("usage: python -m app.retrieval.ingest <folder>", file=sys.stderr)
        return 2
    from app.db.models import SessionLocal
    from app.retrieval.embed import get_embedder
    with SessionLocal() as session:
        report = ingest_documents(session, Path(args[0]), get_embedder())
    print(f"ingested={report.ingested} skipped={report.skipped} errors={len(report.errors)}")
    for error in report.errors:
        print(error, file=sys.stderr)
    return 1 if report.errors else 0


if __name__ == "__main__":
    sys.exit(main())

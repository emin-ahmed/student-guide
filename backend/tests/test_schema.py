import pytest
from sqlalchemy.exc import DBAPIError, IntegrityError

from app.db.models import Chunk, CutoffHistory, Document, Institution, Program


def _inst(db):
    i = Institution(code="I1", name_fr="Inst", status="draft")
    db.add(i)
    db.flush()
    return i


def test_estimate_requires_basis(db):
    inst = _inst(db)
    db.add(Program(code="P1", institution_id=inst.id, status="estimate", basis=None))
    with pytest.raises(IntegrityError):
        db.flush()


def test_status_must_be_known(db):
    inst = _inst(db)
    db.add(Program(code="P1", institution_id=inst.id, status="approved"))
    with pytest.raises(IntegrityError):
        db.flush()


def _document(db):
    d = Document(sha256="a" * 64, file="f.pdf", title="T", language="fr")
    db.add(d)
    db.flush()
    return d


def test_chunk_embedding_dimension(db):
    d = _document(db)
    db.add(Chunk(document_id=d.id, ordinal=0, content="c", content_norm="c", embedding=[0.1] * 1024))
    db.flush()
    db.expire_all()
    assert len(db.query(Chunk).one().embedding) == 1024
    db.add(Chunk(document_id=d.id, ordinal=1, content="c", content_norm="c", embedding=[0.1] * 3))
    with pytest.raises((DBAPIError, ValueError)):
        db.flush()


def test_cutoff_null_series_is_unique(db):
    inst = _inst(db)
    p = Program(code="P1", institution_id=inst.id, status="draft")
    db.add(p)
    db.flush()
    db.add(CutoffHistory(program_id=p.id, year=2024, bac_series=None, last_admitted_score=10, status="draft"))
    db.flush()
    db.add(CutoffHistory(program_id=p.id, year=2024, bac_series=None, last_admitted_score=11, status="draft"))
    with pytest.raises(IntegrityError):
        db.flush()

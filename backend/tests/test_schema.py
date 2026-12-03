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


def _program(db):
    inst = _inst(db)
    p = Program(code="P1", institution_id=inst.id, status="draft")
    db.add(p)
    db.flush()
    return p


def _cutoff(p, **kw):
    base = dict(program_id=p.id, year=2024, bac_series="SN", last_admitted_rank=100, is_full=True, status="draft")
    return CutoffHistory(**{**base, **kw})


def test_cutoff_series_year_is_unique(db):
    p = _program(db)
    db.add(_cutoff(p))
    db.flush()
    db.add(_cutoff(p, last_admitted_rank=120))
    with pytest.raises(IntegrityError):
        db.flush()


@pytest.mark.parametrize("kw", [
    {"last_admitted_rank": 0},
    {"first_admitted_rank": 0},
    {"capacity": -1},
    {"first_admitted_rank": 101},  # first > last
    {"bac_series": None},
])
def test_cutoff_checks(db, kw):
    p = _program(db)
    db.add(_cutoff(p, **kw))
    with pytest.raises(IntegrityError):
        db.flush()


def test_cutoff_valid_row(db):
    p = _program(db)
    db.add(_cutoff(p, first_admitted_rank=1, capacity=0, is_full=False))
    db.flush()


def test_cutoff_unknown_fill_allowed(db):
    """is_full NULL with capacity NULL = fill unknown (capacity not published)."""
    p = _program(db)
    db.add(_cutoff(p, capacity=None, is_full=None))
    db.flush()
    assert db.query(CutoffHistory).one().is_full is None

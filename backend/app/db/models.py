"""SQLAlchemy models mirroring schema.sql (the source of truth), plus the engine."""
from __future__ import annotations

from contextlib import contextmanager
from datetime import date
from decimal import Decimal
from pathlib import Path

from pgvector.sqlalchemy import Vector
from sqlalchemy import Date, ForeignKey, Numeric, Text, create_engine, text
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

from app.config import settings

SCHEMA_FILE = Path(__file__).with_name("schema.sql")

engine = create_engine(settings.database_url, pool_pre_ping=True)
SessionLocal = sessionmaker(engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


class FactMixin:
    """Columns every fact-bearing row carries."""
    source_url: Mapped[str | None] = mapped_column(Text)
    verified_on: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(Text, default="draft", server_default="draft")
    basis: Mapped[str | None] = mapped_column(Text)


class Institution(FactMixin, Base):
    __tablename__ = "institution"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(Text, unique=True)
    name_fr: Mapped[str] = mapped_column(Text)
    name_ar: Mapped[str | None] = mapped_column(Text)
    city: Mapped[str | None] = mapped_column(Text)
    website: Mapped[str | None] = mapped_column(Text)
    contact_phone: Mapped[str | None] = mapped_column(Text)
    contact_email: Mapped[str | None] = mapped_column(Text)


class Program(FactMixin, Base):
    __tablename__ = "program"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(Text, unique=True)
    institution_id: Mapped[int] = mapped_column(ForeignKey("institution.id"))
    name_fr: Mapped[str | None] = mapped_column(Text)
    name_ar: Mapped[str | None] = mapped_column(Text)
    degree_level: Mapped[str | None] = mapped_column(Text)
    duration_years: Mapped[int | None]
    teaching_language: Mapped[str | None] = mapped_column(Text)
    annual_fee_mru: Mapped[int | None]
    places: Mapped[int | None]
    description_fr: Mapped[str | None] = mapped_column(Text)
    description_ar: Mapped[str | None] = mapped_column(Text)


class AdmissionRule(FactMixin, Base):
    __tablename__ = "admission_rule"
    id: Mapped[int] = mapped_column(primary_key=True)
    program_id: Mapped[int] = mapped_column(ForeignKey("program.id"), unique=True)
    accepted_series: Mapped[str | None] = mapped_column(Text)
    selection_method: Mapped[str | None] = mapped_column(Text)
    weights: Mapped[str | None] = mapped_column(Text)
    min_average: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    exam_info_fr: Mapped[str | None] = mapped_column(Text)
    exam_info_ar: Mapped[str | None] = mapped_column(Text)
    application_deadline: Mapped[date | None] = mapped_column(Date)


class CutoffHistory(FactMixin, Base):
    __tablename__ = "cutoff_history"
    id: Mapped[int] = mapped_column(primary_key=True)
    program_id: Mapped[int] = mapped_column(ForeignKey("program.id"))
    year: Mapped[int]
    bac_series: Mapped[str | None] = mapped_column(Text)
    last_admitted_score: Mapped[Decimal] = mapped_column(Numeric(5, 2))


class Procedure(FactMixin, Base):
    __tablename__ = "procedure"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(Text, unique=True)
    institution_id: Mapped[int | None] = mapped_column(ForeignKey("institution.id"))
    name_fr: Mapped[str | None] = mapped_column(Text)
    name_ar: Mapped[str | None] = mapped_column(Text)
    steps_fr: Mapped[str | None] = mapped_column(Text)
    steps_ar: Mapped[str | None] = mapped_column(Text)
    documents_fr: Mapped[str | None] = mapped_column(Text)
    documents_ar: Mapped[str | None] = mapped_column(Text)
    deadline: Mapped[str | None] = mapped_column(Text)
    office_contact: Mapped[str | None] = mapped_column(Text)


class Document(FactMixin, Base):
    __tablename__ = "document"
    id: Mapped[int] = mapped_column(primary_key=True)
    sha256: Mapped[str] = mapped_column(Text, unique=True)
    file: Mapped[str] = mapped_column(Text)
    title: Mapped[str | None] = mapped_column(Text)
    language: Mapped[str | None] = mapped_column(Text)
    institution_id: Mapped[int | None] = mapped_column(ForeignKey("institution.id"))


class Chunk(Base):
    __tablename__ = "chunk"
    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("document.id", ondelete="CASCADE"))
    ordinal: Mapped[int]
    content: Mapped[str] = mapped_column(Text)
    content_norm: Mapped[str] = mapped_column(Text)
    embedding = mapped_column(Vector(1024))


@contextmanager
def session_scope():
    session: Session = SessionLocal()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def apply_schema(eng=engine) -> None:
    """Run schema.sql (idempotent only for the extension; tables must not exist)."""
    with eng.begin() as conn:
        conn.exec_driver_sql(SCHEMA_FILE.read_text())

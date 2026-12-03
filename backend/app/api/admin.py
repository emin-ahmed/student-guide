"""Admin API: review drafts, approve them as official/estimate, correct a cutoff's ranks."""
import secrets
from datetime import date
from decimal import Decimal
from typing import Any, Literal

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.chat import get_db
from app.config import settings
from app.db.models import AdmissionRule, CutoffHistory, Document, Institution, Procedure, Program

PLACEHOLDER_KEY = "change-me"
ESTIMATE_NEEDS_BASIS = "An estimate needs a basis (where the figure comes from)."
NEEDS_SOURCE = "An approved entry needs a source link (http or https)."
VISIBLE = ("official", "estimate")
Status = Literal["draft", "official", "estimate"]

TABLES = {
    "institutions": Institution, "programs": Program, "admission_rules": AdmissionRule,
    "cutoffs": CutoffHistory, "procedures": Procedure, "documents": Document,
}


def require_admin(x_admin_key: str | None = Header(default=None)) -> None:
    configured = settings.admin_api_key
    if not configured or configured == PLACEHOLDER_KEY:
        raise HTTPException(401, "Admin API is not configured")
    if x_admin_key is None or not secrets.compare_digest(x_admin_key.encode(), configured.encode()):
        raise HTTPException(401, "Invalid admin key")


router = APIRouter(dependencies=[Depends(require_admin)])


class PatchIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Status | None = None
    basis: str | None = None
    source_url: str | None = None
    last_admitted_rank: int | None = Field(default=None, ge=1, strict=True)
    first_admitted_rank: int | None = Field(default=None, ge=1, strict=True)
    capacity: int | None = Field(default=None, ge=0, strict=True)
    is_full: bool | None = Field(default=None, strict=True)


CUTOFF_ONLY = ("last_admitted_rank", "first_admitted_rank", "capacity", "is_full")


def _model(table: str):
    if table not in TABLES:
        raise HTTPException(404, f"Unknown table: {table}")
    return TABLES[table]


def _label(table: str, row, db: Session) -> str:
    if table in ("institutions", "programs", "procedures"):
        return row.code
    if table == "admission_rules":
        return db.get(Program, row.program_id).code
    if table == "cutoffs":
        return f"{db.get(Program, row.program_id).code} {row.year} {row.bac_series or 'all'}"
    return row.title or row.file


def _blocked_by(table: str, row, db: Session) -> list[str]:
    parents = []
    if table in ("cutoffs", "admission_rules"):
        program = db.get(Program, row.program_id)
        parents = [program, db.get(Institution, program.institution_id)]
    elif table == "programs":
        parents = [db.get(Institution, row.institution_id)]
    elif table in ("procedures", "documents") and row.institution_id:
        parents = [db.get(Institution, row.institution_id)]
    return [p.code for p in parents if p.status not in VISIBLE]


def _json(value: Any) -> Any:
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, date):
        return value.isoformat()
    return value


def _out(table: str, row, db: Session) -> dict:
    data = {c.name: _json(getattr(row, c.key)) for c in row.__table__.columns}
    data["label"] = _label(table, row, db)
    data["blocked_by"] = _blocked_by(table, row, db)
    return data


@router.get("/entries")
def entries(table: str, status: Status | None = None, db: Session = Depends(get_db)):
    model = _model(table)
    stmt = select(model)
    if status:
        stmt = stmt.where(model.status == status)
    rows = sorted((_out(table, r, db) for r in db.scalars(stmt)), key=lambda r: r["label"])
    return rows


@router.patch("/{table}/{row_id}")
def patch(table: str, row_id: int, body: PatchIn, db: Session = Depends(get_db)):
    model = _model(table)
    changes = {k: getattr(body, k) for k in body.model_fields_set}
    for key in CUTOFF_ONLY:
        if key in changes and table != "cutoffs":
            raise HTTPException(422, f"{key} is only editable on cutoffs")
    # status and last_admitted_rank are NOT NULL; is_full may be NULL (fill unknown) but an admin
    # only ever sets it to true or false, so for all three null means "unchanged".
    for key in ("status", "last_admitted_rank", "is_full"):
        if changes.get(key) is None:
            changes.pop(key, None)
    url = changes.get("source_url")
    if url and not url.startswith(("http://", "https://")):
        raise HTTPException(422, NEEDS_SOURCE)
    row = db.get(model, row_id)
    if row is None:
        raise HTTPException(404, f"No {table} entry with id {row_id}")
    for key, value in changes.items():
        setattr(row, key, value)
    if table == "cutoffs" and row.first_admitted_rank is not None and row.first_admitted_rank > row.last_admitted_rank:
        db.rollback()
        raise HTTPException(422, "first_admitted_rank cannot be greater than last_admitted_rank")
    if row.status == "estimate" and not (row.basis or "").strip():
        db.rollback()
        raise HTTPException(422, ESTIMATE_NEEDS_BASIS)
    if row.status in VISIBLE and not (row.source_url or "").startswith(("http://", "https://")):
        db.rollback()
        raise HTTPException(422, NEEDS_SOURCE)
    if changes.get("status") in ("official", "estimate"):
        row.verified_on = date.today()
    try:
        db.flush()
        out = _out(table, row, db)
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(422, "The change violates a data rule") from exc
    return out

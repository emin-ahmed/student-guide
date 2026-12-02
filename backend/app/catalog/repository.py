"""Read side of the catalog. Only rows a student may see leave this module.

A row is visible when its own status is in VISIBLE_STATUSES and so is the status
of every row it hangs from (institution -> program -> rule/cutoff).
"""
import logging
import math
from dataclasses import dataclass
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import AdmissionRule, CutoffHistory, Institution, Procedure, Program
from app.orientation.engine import Cutoff, ProgramRule, SelectionMethod
from app.retrieval.text import normalize

logger = logging.getLogger(__name__)

VISIBLE_STATUSES = ("official", "estimate")


@dataclass
class ProgramView:
    code: str
    institution_code: str
    institution_name_fr: str
    institution_name_ar: str | None
    name_fr: str | None
    name_ar: str | None
    degree_level: str | None
    duration_years: int | None
    teaching_language: str | None
    annual_fee_mru: int | None
    places: int | None
    description_fr: str | None
    description_ar: str | None
    source_url: str | None
    verified_on: date | None
    status: str


@dataclass
class ProcedureView:
    code: str
    institution_code: str | None
    name_fr: str | None
    name_ar: str | None
    steps_fr: list[str]
    steps_ar: list[str]
    documents_fr: list[str]
    documents_ar: list[str]
    deadline: str | None
    office_contact: str | None
    source_url: str | None
    verified_on: date | None
    status: str


def parse_weights(raw: str | None) -> dict[str, float]:
    """Parse 'key:number;key:number'. Raises ValueError if malformed, empty or summing to 0."""
    weights: dict[str, float] = {}
    for part in (raw or "").split(";"):
        if not part.strip():
            continue
        key, sep, value = part.partition(":")
        key = key.strip()
        if not sep or not key:
            raise ValueError(f"bad weight {part.strip()!r}, expected key:number")
        try:
            number = float(value)
        except ValueError:
            raise ValueError(f"bad weight {part.strip()!r}, expected key:number") from None
        if not math.isfinite(number):
            raise ValueError(f"non-finite weight {part.strip()!r}")
        if number < 0:
            raise ValueError(f"negative weight {part.strip()!r}")
        weights[key] = number
    if not weights:
        raise ValueError("weights are empty")
    if sum(weights.values()) <= 0:
        raise ValueError("weights sum to 0")
    return weights


def _split(raw: str | None, sep: str) -> list[str]:
    return [p.strip() for p in (raw or "").split(sep) if p.strip()]


def _matches(query: str, *fields: str | None) -> bool:
    haystack = normalize(" ".join(f for f in fields if f))
    return all(token in haystack for token in normalize(query).split())


def _program_view(program: Program, inst: Institution) -> ProgramView:
    return ProgramView(
        code=program.code, institution_code=inst.code,
        institution_name_fr=inst.name_fr, institution_name_ar=inst.name_ar,
        name_fr=program.name_fr, name_ar=program.name_ar, degree_level=program.degree_level,
        duration_years=program.duration_years, teaching_language=program.teaching_language,
        annual_fee_mru=program.annual_fee_mru, places=program.places,
        description_fr=program.description_fr, description_ar=program.description_ar,
        source_url=program.source_url, verified_on=program.verified_on, status=program.status)


def _visible_programs():
    return (select(Program, Institution).join(Institution, Program.institution_id == Institution.id)
            .where(Program.status.in_(VISIBLE_STATUSES), Institution.status.in_(VISIBLE_STATUSES)))


def query_programs(session: Session, institution_code: str | None = None, text: str | None = None,
                   degree_level: str | None = None, limit: int = 20) -> list[ProgramView]:
    stmt = _visible_programs().order_by(Program.code)
    if institution_code:
        stmt = stmt.where(Institution.code == institution_code)
    if degree_level:
        stmt = stmt.where(Program.degree_level == degree_level)
    views = []
    for program, inst in session.execute(stmt):
        if text and not _matches(text, program.name_fr, program.name_ar, program.description_fr,
                                 program.description_ar, inst.name_fr, inst.name_ar):
            continue
        views.append(_program_view(program, inst))
        if len(views) >= limit:
            break
    return views


def get_programs(session: Session, codes: list[str]) -> dict[str, ProgramView]:
    if not codes:
        return {}
    stmt = _visible_programs().where(Program.code.in_(codes))
    return {p.code: _program_view(p, i) for p, i in session.execute(stmt)}


def find_procedures(session: Session, text: str, institution_code: str | None = None) -> list[ProcedureView]:
    stmt = (select(Procedure, Institution)
            .join(Institution, Procedure.institution_id == Institution.id, isouter=True)
            .where(Procedure.status.in_(VISIBLE_STATUSES))
            # ministry-level procedures (no institution) need only their own status
            .where((Procedure.institution_id.is_(None)) | (Institution.status.in_(VISIBLE_STATUSES)))
            .order_by(Procedure.code))
    if institution_code:
        stmt = stmt.where(Institution.code == institution_code)
    views = []
    for proc, inst in session.execute(stmt):
        if not _matches(text, proc.name_fr, proc.name_ar):
            continue
        views.append(ProcedureView(
            code=proc.code, institution_code=inst.code if inst else None,
            name_fr=proc.name_fr, name_ar=proc.name_ar,
            steps_fr=_split(proc.steps_fr, "|"), steps_ar=_split(proc.steps_ar, "|"),
            documents_fr=_split(proc.documents_fr, ";"), documents_ar=_split(proc.documents_ar, ";"),
            deadline=proc.deadline, office_contact=proc.office_contact,
            source_url=proc.source_url, verified_on=proc.verified_on, status=proc.status))
    return views


def load_rules(session: Session) -> list[ProgramRule]:
    rules_stmt = (select(AdmissionRule, Program)
                  .join(Program, AdmissionRule.program_id == Program.id)
                  .join(Institution, Program.institution_id == Institution.id)
                  .where(AdmissionRule.status.in_(VISIBLE_STATUSES),
                         Program.status.in_(VISIBLE_STATUSES),
                         Institution.status.in_(VISIBLE_STATUSES))
                  .order_by(Program.code))
    cutoffs_stmt = select(CutoffHistory).where(CutoffHistory.status.in_(VISIBLE_STATUSES))
    cutoffs: dict[int, list[Cutoff]] = {}
    for c in session.scalars(cutoffs_stmt):
        cutoffs.setdefault(c.program_id, []).append(
            Cutoff(c.year, float(c.last_admitted_score), c.status, c.bac_series, c.source_url,
                   c.verified_on.isoformat() if c.verified_on else None))
    rules = []
    for rule, program in session.execute(rules_stmt):
        if not rule.selection_method:
            logger.warning("skipping rule for %s: no selection_method", program.code)
            continue
        try:
            weights = parse_weights(rule.weights)
        except ValueError as exc:
            logger.warning("skipping rule for %s: %s", program.code, exc)
            continue  # unusable rule: the engine cannot score it
        rules.append(ProgramRule(
            program_code=program.code,
            accepted_series=frozenset(_split(rule.accepted_series, ";")),
            selection_method=SelectionMethod(rule.selection_method),
            weights=weights,
            min_average=float(rule.min_average) if rule.min_average is not None else None,
            cutoffs=tuple(sorted(cutoffs.get(program.id, []), key=lambda c: (c.year, c.bac_series or "")))))
    return rules


def list_bac_series(session: Session) -> list[str]:
    return sorted({s for r in load_rules(session) for s in r.accepted_series})


def required_grades(session: Session, bac_series: str) -> list[str]:
    return sorted({k for r in load_rules(session) if bac_series in r.accepted_series for k in r.weights})


def institution_contacts(session: Session, codes: list[str]) -> dict[str, dict]:
    """Contact details of visible institutions, so the model can point students to an office."""
    if not codes:
        return {}
    stmt = select(Institution).where(Institution.code.in_(codes), Institution.status.in_(VISIBLE_STATUSES))
    return {i.code: {"name_fr": i.name_fr, "name_ar": i.name_ar, "website": i.website,
                     "contact_phone": i.contact_phone, "contact_email": i.contact_email}
            for i in session.scalars(stmt)}

"""Agent tools: plain functions over the catalog, search and rules engine.

Every fact in a tool result carries source_url, status and verified_on; sources are
collected on the ToolContext so the API can show them to the student.
"""
import json
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from sqlalchemy.orm import Session

from app.catalog import repository as repo
from app.orientation.engine import EligibilityResult, StudentProfile, evaluate
from app.retrieval.search import search

SEARCH_K = 6
PROGRAM_LIMIT = 20


@dataclass
class SourceRef:
    title: str
    url: str
    status: str
    verified_on: str | None


@dataclass
class ToolContext:
    session: Session
    embedder: object
    profile: StudentProfile | None = None
    sources: list[SourceRef] = field(default_factory=list)
    used: list[str] = field(default_factory=list)
    eligibility: list[EligibilityResult] | None = None


class ToolError(Exception):
    """A problem the model can relay to the student."""


def _default(o):
    if isinstance(o, date):
        return o.isoformat()
    if isinstance(o, Decimal):
        return float(o)
    raise TypeError(f"not serializable: {type(o)}")


def _dump(data: dict) -> str:
    return json.dumps(data, ensure_ascii=False, default=_default)


def _iso(d: date | None) -> str | None:
    return d.isoformat() if d else None


def _add_source(ctx: ToolContext, title: str | None, url: str | None, status: str, verified_on: date | None):
    if not url or any(s.url == url for s in ctx.sources):
        return
    ctx.sources.append(SourceRef(title or url, url, status, _iso(verified_on)))


def _contacts(ctx: ToolContext, codes) -> dict:
    return repo.institution_contacts(ctx.session, sorted({c for c in codes if c}))


def _program_dict(p: repo.ProgramView) -> dict:
    return {
        "code": p.code, "institution_code": p.institution_code,
        "institution_name_fr": p.institution_name_fr, "institution_name_ar": p.institution_name_ar,
        "name_fr": p.name_fr, "name_ar": p.name_ar, "degree_level": p.degree_level,
        "duration_years": p.duration_years, "teaching_language": p.teaching_language,
        "annual_fee_mru": p.annual_fee_mru, "places": p.places,
        "description_fr": p.description_fr, "description_ar": p.description_ar,
        "source_url": p.source_url, "verified_on": _iso(p.verified_on), "status": p.status}


def _search_documents(ctx: ToolContext, args: dict) -> dict:
    query = (args.get("query") or "").strip()
    if not query:
        raise ToolError("query is required")
    hits = search(ctx.session, query, ctx.embedder, k=SEARCH_K, institution_code=args.get("institution_code") or None)
    for h in hits:
        _add_source(ctx, h.document_title, h.source_url, h.status, h.verified_on)
    return {"results": [{"text": h.text, "document_title": h.document_title,
                         "institution_code": h.institution_code, "source_url": h.source_url,
                         "verified_on": _iso(h.verified_on), "status": h.status} for h in hits],
            "institution_contact": _contacts(ctx, (h.institution_code for h in hits))}


def _query_programs(ctx: ToolContext, args: dict) -> dict:
    programs = repo.query_programs(
        ctx.session, institution_code=args.get("institution_code") or None, text=args.get("text") or None,
        degree_level=args.get("degree_level") or None, limit=PROGRAM_LIMIT)
    for p in programs:
        _add_source(ctx, p.name_fr, p.source_url, p.status, p.verified_on)
    return {"programs": [_program_dict(p) for p in programs],
            "institution_contact": _contacts(ctx, (p.institution_code for p in programs))}


def _get_procedure(ctx: ToolContext, args: dict) -> dict:
    text = (args.get("text") or "").strip()
    if not text:
        raise ToolError("text is required")
    procs = repo.find_procedures(ctx.session, text, institution_code=args.get("institution_code") or None)
    for p in procs:
        _add_source(ctx, p.name_fr, p.source_url, p.status, p.verified_on)
    return {"procedures": [{
        "code": p.code, "institution_code": p.institution_code, "name_fr": p.name_fr, "name_ar": p.name_ar,
        "steps_fr": p.steps_fr, "steps_ar": p.steps_ar, "documents_fr": p.documents_fr,
        "documents_ar": p.documents_ar, "deadline": p.deadline, "office_contact": p.office_contact,
        "source_url": p.source_url, "verified_on": _iso(p.verified_on), "status": p.status} for p in procs],
        "institution_contact": _contacts(ctx, (p.institution_code for p in procs))}


def _parse_grade(subject: str, value) -> float:
    if isinstance(value, bool):
        raise ToolError(f"grade '{subject}' is not a number")
    if isinstance(value, str):
        value = value.strip().replace(",", ".")
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ToolError(f"grade '{subject}' is not a number: {value!r}") from None
    if number != number or number in (float("inf"), float("-inf")):
        raise ToolError(f"grade '{subject}' is not a valid number")
    return number


def _check_eligibility(ctx: ToolContext, args: dict) -> dict:
    series, grades = args.get("bac_series"), args.get("grades")
    if series or grades:
        if not series or not grades:
            raise ToolError("Provide both bac_series and grades together; ask the student for the missing one.")
        if not isinstance(grades, dict):
            raise ToolError("grades must be an object of subject to number")
        try:
            profile = StudentProfile(str(series).strip(), {k: _parse_grade(k, v) for k, v in grades.items()})
        except ValueError as exc:
            raise ToolError(str(exc)) from None
    elif ctx.profile is not None:
        profile = ctx.profile
    else:
        raise ToolError("No student profile yet: ask the student for their bac series and their grades "
                        "(moyenne generale plus subject grades, on /20).")
    results = evaluate(profile, repo.load_rules(ctx.session))
    ctx.eligibility = results
    views = repo.get_programs(ctx.session, [r.program_code for r in results])
    years = sorted({y for r in results for y in r.years_used})
    out = []
    for r in results:
        v = views.get(r.program_code)
        if v:
            _add_source(ctx, v.name_fr, v.source_url, v.status, v.verified_on)
        out.append({
            "program_code": r.program_code,
            "name_fr": v.name_fr if v else None, "name_ar": v.name_ar if v else None,
            "institution_code": v.institution_code if v else None,
            "institution_name_fr": v.institution_name_fr if v else None,
            "institution_name_ar": v.institution_name_ar if v else None,
            "band": r.band.value, "score": r.score, "years_used": list(r.years_used),
            "cutoff_min": r.cutoff_min, "cutoff_max": r.cutoff_max, "cutoff_status": r.cutoff_status,
            "missing_grades": list(r.missing_grades),
            "source_url": v.source_url if v else None,
            "program_status": v.status if v else None,
            "verified_on": _iso(v.verified_on) if v else None})
    return {"bac_series": profile.bac_series, "results": out,
            "years": f"{years[0]}–{years[-1]}" if years else None,
            "institution_contact": _contacts(ctx, (o["institution_code"] for o in out))}


_HANDLERS = {
    "search_documents": _search_documents,
    "query_programs": _query_programs,
    "check_eligibility": _check_eligibility,
    "get_procedure": _get_procedure,
}

_INST = {"type": "string", "description": "Institution code, e.g. SUPNUM (optional)."}

TOOLS: list[dict] = [
    {"name": "search_documents",
     "description": "Search indexed official documents (regulations, guides, fee notices) and return passages "
                    "with their source, status and verified date.",
     "input_schema": {"type": "object", "properties": {
         "query": {"type": "string", "description": "What to look for, in the student's words."},
         "institution_code": _INST}, "required": ["query"]}},
    {"name": "query_programs",
     "description": "List programs from the catalog (fees, places, duration, language) with sources.",
     "input_schema": {"type": "object", "properties": {
         "institution_code": _INST,
         "text": {"type": "string", "description": "Words in the program or institution name (optional)."},
         "degree_level": {"type": "string", "description": "e.g. licence, master (optional)."}}}},
    {"name": "check_eligibility",
     "description": "Run the rules engine on the student's bac series and grades and return the programs they are "
                    "eligible for with admission-chance bands. Falls back to the profile already given in the "
                    "session when called without arguments.",
     "input_schema": {"type": "object", "properties": {
         "bac_series": {"type": "string", "description": "Bac series, e.g. D, C, A."},
         "grades": {"type": "object", "additionalProperties": {"type": ["number", "string"]},
                    "description": "Subject to grade on /20; must include 'moyenne' (general average)."}}}},
    {"name": "get_procedure",
     "description": "Find an administrative procedure (enrollment, scholarship, equivalence): steps, documents, "
                    "deadline and the office to contact.",
     "input_schema": {"type": "object", "properties": {
         "text": {"type": "string", "description": "Words in the procedure name."},
         "institution_code": _INST}, "required": ["text"]}},
]


def run_tool(ctx: ToolContext, name: str, tool_input: dict) -> tuple[str, bool]:
    handler = _HANDLERS.get(name)
    if handler is None:
        return _dump({"error": f"unknown tool: {name}"}), True
    ctx.used.append(name)
    try:
        return _dump(handler(ctx, tool_input or {})), False
    except ToolError as exc:
        return _dump({"error": str(exc)}), True

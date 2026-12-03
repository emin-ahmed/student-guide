"""Agent tools: plain functions over the catalog, search and rules engine.

Every fact in a tool result carries source_url, status and verified_on; sources are
collected on the ToolContext so the API can show them to the student.
"""
import json
import logging
from dataclasses import dataclass, field
from datetime import date

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.catalog import repository as repo
from app.catalog.mesrs import SOURCE_URL as MINISTRY_STATS_URL
from app.orientation.engine import EligibilityResult, StudentProfile, evaluate
from app.orientation.rank import parse_rank
from app.retrieval.embed import EmbedderUnavailable
from app.retrieval.search import search

logger = logging.getLogger(__name__)

SEARCH_K = 6
PROGRAM_LIMIT = 20

# Every ministry cutoff shares one URL; the source list shows it once per status under this title.
MINISTRY_SOURCE_TITLE = {"fr": "Plateforme d'orientation du ministère — données d'orientation",
                         "ar": "منصة التوجيه التابعة للوزارة — بيانات التوجيه"}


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
    lang: str | None = None  # the student's language, for source titles; None = French
    sources: list[SourceRef] = field(default_factory=list)
    used: list[str] = field(default_factory=list)
    eligibility: list[EligibilityResult] | None = None


class ToolError(Exception):
    """A problem the model can relay to the student."""


def _default(o):
    if isinstance(o, date):
        return o.isoformat()
    raise TypeError(f"not serializable: {type(o)}")


def _dump(data: dict) -> str:
    return json.dumps(data, ensure_ascii=False, default=_default)


def _iso(d: date | None) -> str | None:
    return d.isoformat() if d else None


def _add_source(ctx: ToolContext, title: str | None, url: str | None, status: str, verified_on: date | None):
    """Collect a source once per (url, status), so an official and an estimate figure from the
    same page each keep their label."""
    if not url or any(s.url == url and s.status == status for s in ctx.sources):
        return
    if url == MINISTRY_STATS_URL:
        title = MINISTRY_SOURCE_TITLE.get(ctx.lang or "fr", MINISTRY_SOURCE_TITLE["fr"])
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


def _str(args: dict, key: str, required: bool = False) -> str | None:
    value = args.get(key)
    if value is None or value == "":
        if required:
            raise ToolError(f"{key} is required")
        return None
    if not isinstance(value, str):
        raise ToolError(f"{key} must be a string")
    value = value.strip()
    if required and not value:
        raise ToolError(f"{key} is required")
    return value or None


def _search_documents(ctx: ToolContext, args: dict) -> dict:
    query = _str(args, "query", required=True)
    try:
        hits = search(ctx.session, query, ctx.embedder, k=SEARCH_K, institution_code=_str(args, "institution_code"))
    except EmbedderUnavailable:
        raise ToolError("document search unavailable; use the catalog tools or give the student the "
                        "institution contact") from None
    for h in hits:
        _add_source(ctx, h.document_title, h.source_url, h.status, h.verified_on)
    return {"results": [{"text": h.text, "document_title": h.document_title,
                         "institution_code": h.institution_code, "source_url": h.source_url,
                         "verified_on": _iso(h.verified_on), "status": h.status} for h in hits],
            "institution_contact": _contacts(ctx, (h.institution_code for h in hits))}


def _query_programs(ctx: ToolContext, args: dict) -> dict:
    programs = repo.query_programs(
        ctx.session, institution_code=_str(args, "institution_code"), text=_str(args, "text"),
        degree_level=_str(args, "degree_level"), limit=PROGRAM_LIMIT)
    for p in programs:
        _add_source(ctx, p.name_fr, p.source_url, p.status, p.verified_on)
    return {"programs": [_program_dict(p) for p in programs],
            "institution_contact": _contacts(ctx, (p.institution_code for p in programs))}


def _get_procedure(ctx: ToolContext, args: dict) -> dict:
    text = _str(args, "text", required=True)
    procs = repo.find_procedures(ctx.session, text, institution_code=_str(args, "institution_code"))
    for p in procs:
        _add_source(ctx, p.name_fr, p.source_url, p.status, p.verified_on)
    return {"procedures": [{
        "code": p.code, "institution_code": p.institution_code, "name_fr": p.name_fr, "name_ar": p.name_ar,
        "steps_fr": p.steps_fr, "steps_ar": p.steps_ar, "documents_fr": p.documents_fr,
        "documents_ar": p.documents_ar, "deadline": p.deadline, "office_contact": p.office_contact,
        "source_url": p.source_url, "verified_on": _iso(p.verified_on), "status": p.status} for p in procs],
        "institution_contact": _contacts(ctx, (p.institution_code for p in procs))}


def _check_eligibility(ctx: ToolContext, args: dict) -> dict:
    series, rank = args.get("bac_series"), args.get("rank")
    given = series not in (None, "") or rank not in (None, "")
    if given:
        if series in (None, "") or rank in (None, ""):
            raise ToolError("Provide both bac_series and rank together; ask the student for the missing one.")
        if not isinstance(series, str):
            raise ToolError("bac_series must be a string")
        try:
            profile = StudentProfile(series.strip(), parse_rank(rank))
        except ValueError as exc:
            raise ToolError(str(exc)) from None
    elif ctx.profile is not None:
        profile = ctx.profile
    else:
        raise ToolError("No student profile yet: ask the student for their bac series and their orientation "
                        "rank in that series (they can look it up on the ministry platform).")
    ctx.profile = profile  # remembered in the session for later turns
    results = evaluate(profile, repo.load_rules(ctx.session))
    ctx.eligibility = results
    views = repo.get_programs(ctx.session, [r.program_code for r in results])
    years = sorted({y for r in results for y in r.years_used})
    out = []
    for r in results:
        v = views.get(r.program_code)
        if v:
            _add_source(ctx, v.name_fr, v.source_url, v.status, v.verified_on)
        for c in r.cutoffs_used:
            _add_source(ctx, f"{v.name_fr if v else r.program_code} ({c.year})", c.source_url, c.status,
                        c.verified_on)
        out.append({
            "program_code": r.program_code,
            "name_fr": v.name_fr if v else None, "name_ar": v.name_ar if v else None,
            "institution_code": v.institution_code if v else None,
            "institution_name_fr": v.institution_name_fr if v else None,
            "institution_name_ar": v.institution_name_ar if v else None,
            "band": r.band.value, "student_rank": r.rank, "years_used": list(r.years_used),
            "filled_years": list(r.filled_years), "unfilled_years": list(r.unfilled_years),
            "unknown_fill_years": list(r.unknown_fill_years),
            "rank_best": r.rank_best, "rank_worst": r.rank_worst, "cutoff_status": r.cutoff_status,
            "cutoffs": [{"year": c.year, "last_rank": c.last_rank, "first_rank": c.first_rank,
                         "capacity": c.capacity, "is_full": c.is_full, "status": c.status,
                         "source_url": c.source_url, "verified_on": _iso(c.verified_on)}
                        for c in r.cutoffs_used],
            "status": r.cutoff_status or (v.status if v else None),
            "source_url": v.source_url if v else None,
            "program_status": v.status if v else None,
            "verified_on": _iso(v.verified_on) if v else None})
    return {"bac_series": profile.bac_series, "results": out,
            "years": (None if not years else str(years[0]) if years[0] == years[-1]
                      else f"{years[0]}–{years[-1]}"),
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
     "description": "Run the rules engine on the student's bac series and orientation rank (a lower rank is "
                    "better) and return the programs they are eligible for with admission-chance bands. Each "
                    "result splits its years into filled_years, unfilled_years (did not fill: every applicant of "
                    "the series who chose it was admitted) and unknown_fill_years (capacity not published, so "
                    "whether it filled is unknown; such a cutoff has is_full null). Falls back to the profile "
                    "already given in the session when called without arguments.",
     "input_schema": {"type": "object", "properties": {
         "bac_series": {"type": "string", "description": "Bac series code, e.g. M, SN, TM, TS, LO, LM, LA."},
         "rank": {"type": ["integer", "string"],
                  "description": "The student's orientation rank within their bac series (1 is best)."}}}},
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
    if tool_input is None:
        tool_input = {}
    if not isinstance(tool_input, dict):
        return _dump({"error": "tool input must be a JSON object"}), True
    ctx.used.append(name)
    try:
        return _dump(handler(ctx, tool_input)), False
    except ToolError as exc:
        return _dump({"error": str(exc)}), True
    except Exception as exc:  # the model must always get a tool_result back
        logger.exception("tool %s failed", name)
        if isinstance(exc, SQLAlchemyError):
            ctx.session.rollback()  # keep the session usable for the next call
        return _dump({"error": f"tool {name} failed; try different arguments or tell the student "
                               "the information is unavailable"}), True

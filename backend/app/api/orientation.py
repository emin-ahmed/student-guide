import logging
from datetime import date
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.agent.brain import AIUnavailable, Brain
from app.api.chat import get_brain, get_db
from app.catalog import repository as repo
from app.orientation.engine import EligibilityResult, StudentProfile, evaluate
from app.orientation.grades import parse_grade
from app.sessions import sessions

log = logging.getLogger(__name__)
router = APIRouter()
MAX_REASON = 400

DISCLAIMER = {
    "fr": "Basé sur les résultats de {years}. Le score de cette année dépend des choix des étudiants de cette année.",
    "ar": "استنادًا إلى نتائج {years}. تعتمد عتبة هذا العام على اختيارات طلاب هذا العام.",
}
ERRORS = {
    "grades": {"fr": "Les notes doivent être des nombres entre 0 et 20.",
               "ar": "يجب أن تكون العلامات أرقامًا بين 0 و20."},
    "moyenne": {"fr": "La moyenne générale est obligatoire.", "ar": "المعدل العام مطلوب."},
    "series": {"fr": "Série du bac inconnue.", "ar": "شعبة البكالوريا غير معروفة."},
}


class OrientationIn(BaseModel):
    session_id: str = Field(min_length=8, max_length=64)
    bac_series: str = Field(min_length=1, max_length=20)
    grades: dict[str, Any]  # parse_grade decides (rejects bool/null/blank)
    interests: str = Field(default="", max_length=500)
    lang: Literal["ar", "fr"]


class CutoffOut(BaseModel):
    year: int
    score: float
    status: str
    source_url: str | None = None
    verified_on: str | None = None


class ResultOut(BaseModel):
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
    program_source_url: str | None
    verified_on: date | None
    status: str
    band: str
    score: float | None
    years_used: list[int]
    cutoff_min: float | None
    cutoff_max: float | None
    cutoff_status: str | None
    missing_grades: list[str]
    cutoffs: list[CutoffOut]
    institution_contact: dict | None
    reason: str | None


class OrientationOut(BaseModel):
    results: list[ResultOut]
    explanation_available: bool
    disclaimer: str


def format_years(years) -> str | None:
    years = sorted(set(years))
    if not years:
        return None
    return str(years[0]) if years[0] == years[-1] else f"{years[0]}–{years[-1]}"


def apply_ranking(results: list[EligibilityResult], order: list[str]) -> list[EligibilityResult]:
    """Reorder `results` by `order` within each band; the engine's band order is kept.

    Codes in `order` that are not in `results` are ignored; results missing from `order` keep
    their engine order after the ranked ones.
    """
    position = {code: i for i, code in enumerate(order)}
    out: list[EligibilityResult] = []
    i = 0
    while i < len(results):
        j = i
        while j < len(results) and results[j].band == results[i].band:
            j += 1
        out += sorted(results[i:j], key=lambda r: position.get(r.program_code, len(position)))  # stable
        i = j
    return out


def _profile(body: OrientationIn) -> StudentProfile:
    lang = body.lang

    def fail(key):
        return HTTPException(status_code=422, detail=ERRORS[key][lang])

    moyenne = body.grades.get("moyenne")
    if moyenne is None or (isinstance(moyenne, str) and not moyenne.strip()):
        raise fail("moyenne")
    try:
        grades = {k: parse_grade(k, v) for k, v in body.grades.items()}
        return StudentProfile(body.bac_series.strip(), grades)
    except ValueError:
        raise fail("grades") from None


@router.get("/bac-series", response_model=list[str])
def bac_series(db: Session = Depends(get_db)):
    return repo.list_bac_series(db)


@router.get("/required-grades", response_model=list[str])
def required_grades(bac_series: str, db: Session = Depends(get_db)):
    return repo.required_grades(db, bac_series)


@router.post("/orientation", response_model=OrientationOut)
def orientation(body: OrientationIn, brain: Brain = Depends(get_brain),
                db: Session = Depends(get_db)) -> OrientationOut:
    profile = _profile(body)
    if profile.bac_series not in repo.list_bac_series(db):
        raise HTTPException(status_code=422, detail=ERRORS["series"][body.lang])
    sessions.get(body.session_id).profile = profile

    results = evaluate(profile, repo.load_rules(db))
    views = repo.get_programs(db, [r.program_code for r in results])
    dropped = [r.program_code for r in results if r.program_code not in views]
    results = [r for r in results if r.program_code in views]  # never show a program without visible data
    if dropped:
        log.warning("Engine results without a visible program dropped: %s", dropped)
    reasons: dict[str, str] = {}
    explained = False
    if results:
        try:
            ranking = brain.rank_programs(results, views, body.interests, body.lang)
            results = apply_ranking(results, ranking.order)
            reasons = {c: (t if len(t) <= MAX_REASON else t[:MAX_REASON - 1] + "…")
                       for c, t in ranking.reasons.items()}
            explained = bool(reasons)
        except AIUnavailable:
            log.warning("Ranking unavailable; returning engine order")

    contacts = repo.institution_contacts(db, sorted({views[r.program_code].institution_code for r in results}))
    out = []
    for r in results:
        v = views[r.program_code]
        out.append(ResultOut(
            code=v.code, institution_code=v.institution_code, institution_name_fr=v.institution_name_fr,
            institution_name_ar=v.institution_name_ar, name_fr=v.name_fr, name_ar=v.name_ar,
            degree_level=v.degree_level, duration_years=v.duration_years,
            teaching_language=v.teaching_language, annual_fee_mru=v.annual_fee_mru, places=v.places,
            description_fr=v.description_fr, description_ar=v.description_ar,
            program_source_url=v.source_url, verified_on=v.verified_on, status=v.status,
            band=r.band.value, score=r.score, years_used=list(r.years_used),
            cutoff_min=r.cutoff_min, cutoff_max=r.cutoff_max, cutoff_status=r.cutoff_status,
            missing_grades=list(r.missing_grades),
            cutoffs=[CutoffOut(year=c.year, score=c.score, status=c.status, source_url=c.source_url,
                               verified_on=c.verified_on) for c in r.cutoffs_used],
            institution_contact=contacts.get(v.institution_code), reason=reasons.get(r.program_code)))
    years = format_years(y for r in results for y in r.years_used)
    return OrientationOut(results=out, explanation_available=explained,
                          disclaimer=DISCLAIMER[body.lang].format(years=years) if years else "")

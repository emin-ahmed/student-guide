"""Pure rules engine: eligibility and admission-chance band from past cutoffs.

No database, no I/O. Grades are on /20.
"""
from dataclasses import dataclass
from enum import StrEnum

EPS = 1e-9


class SelectionMethod(StrEnum):
    bac_ranking = "bac_ranking"
    exam = "exam"
    dossier = "dossier"
    open = "open"


class Band(StrEnum):
    likely = "likely"
    borderline = "borderline"
    unlikely = "unlikely"
    eligible_no_history = "eligible_no_history"
    eligible_to_apply = "eligible_to_apply"
    missing_grades = "missing_grades"


_BAND_ORDER = [
    Band.likely, Band.borderline, Band.eligible_to_apply,
    Band.eligible_no_history, Band.unlikely, Band.missing_grades,
]


@dataclass(frozen=True)
class Cutoff:
    year: int
    score: float
    status: str
    bac_series: str | None
    source_url: str | None = None
    verified_on: str | None = None


@dataclass(frozen=True)
class ProgramRule:
    program_code: str
    accepted_series: frozenset[str]
    selection_method: SelectionMethod
    weights: dict[str, float]
    min_average: float | None
    cutoffs: tuple[Cutoff, ...]


@dataclass(frozen=True)
class StudentProfile:
    bac_series: str
    grades: dict[str, float]

    def __post_init__(self):
        if "moyenne" not in self.grades:
            raise ValueError("grades must include 'moyenne'")
        for name, value in self.grades.items():
            if not 0 <= value <= 20:
                raise ValueError(f"grade '{name}' must be between 0 and 20, got {value}")


@dataclass(frozen=True)
class EligibilityResult:
    program_code: str
    band: Band
    score: float | None
    years_used: tuple[int, ...]
    cutoff_min: float | None
    cutoff_max: float | None
    cutoff_status: str | None
    missing_grades: tuple[str, ...]
    cutoffs_used: tuple[Cutoff, ...] = ()


def compute_score(weights: dict[str, float], grades: dict[str, float]) -> float:
    total = sum(weights.values())
    return round(sum(w * grades[k] for k, w in weights.items()) / total, 2)


def _select_cutoffs(cutoffs, series: str, recent_years: int) -> list[Cutoff]:
    """One cutoff per year (series-specific beats generic), newest `recent_years` years."""
    by_year: dict[int, Cutoff] = {}
    for c in cutoffs:
        if c.bac_series is not None and c.bac_series != series:
            continue
        current = by_year.get(c.year)
        if current is None or (current.bac_series is None and c.bac_series is not None):
            by_year[c.year] = c
    years = sorted(by_year)[-recent_years:]
    return [by_year[y] for y in years]


def _band(score: float, lo: float, hi: float, margin: float) -> Band:
    if hi - lo <= EPS:  # a single distinct cutoff value: +/- margin
        if abs(score - hi) <= margin + EPS:
            return Band.borderline
        return Band.likely if score > hi else Band.unlikely
    if score >= hi - EPS:
        return Band.likely
    if score >= lo - EPS:
        return Band.borderline
    return Band.unlikely


def _evaluate_one(profile, rule, recent_years, margin) -> EligibilityResult | None:
    if profile.bac_series not in rule.accepted_series:
        return None
    if rule.min_average is not None and profile.grades["moyenne"] < rule.min_average:
        return None

    def result(band, score=None, used=(), lo=None, hi=None, status=None, missing=(), cutoffs=()):
        return EligibilityResult(rule.program_code, band, score, tuple(used), lo, hi, status, tuple(missing),
                                 tuple(cutoffs))

    if rule.selection_method in (SelectionMethod.exam, SelectionMethod.dossier):
        return result(Band.eligible_to_apply)

    missing = [k for k in rule.weights if k not in profile.grades]
    if missing:
        return result(Band.missing_grades, missing=missing)

    score = compute_score(rule.weights, profile.grades)
    used = _select_cutoffs(rule.cutoffs, profile.bac_series, recent_years)
    if not used:
        return result(Band.eligible_no_history, score)

    values = [c.score for c in used]
    lo, hi = min(values), max(values)
    status = "estimate" if any(c.status == "estimate" for c in used) else used[-1].status
    return result(_band(score, lo, hi, margin), score, [c.year for c in used], lo, hi, status, cutoffs=used)


def _sort_key(r: EligibilityResult):
    margin = r.score - r.cutoff_max if r.score is not None and r.cutoff_max is not None else None
    if margin is not None:
        return (_BAND_ORDER.index(r.band), 0, -margin, r.program_code)
    return (_BAND_ORDER.index(r.band), 1, -(r.score if r.score is not None else 0.0), r.program_code)


def evaluate(
    profile: StudentProfile,
    rules: list[ProgramRule],
    recent_years: int = 3,
    single_value_margin: float = 0.5,
) -> list[EligibilityResult]:
    results = [_evaluate_one(profile, r, recent_years, single_value_margin) for r in rules]
    return sorted((r for r in results if r is not None), key=_sort_key)

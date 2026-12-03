"""Pure rules engine: eligibility and admission-chance band from past admission ranks.

No database, no I/O. A lower rank is better. Ranks are counted within a bac series.

A cutoff's is_full is True (filled), False (did not fill: never limits) or None (fill unknown,
e.g. the ministry left the capacity unpublished): an unknown year limits `likely` through its
last rank but can never by itself make a program `unlikely` (spec amendment 2026-12-03b).
"""
import math
from dataclasses import dataclass
from datetime import date
from enum import StrEnum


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


_BAND_ORDER = [
    Band.likely, Band.borderline, Band.eligible_to_apply,
    Band.eligible_no_history, Band.unlikely,
]


@dataclass(frozen=True)
class Cutoff:
    year: int
    bac_series: str
    last_rank: int
    is_full: bool | None  # None = fill unknown (capacity not published)
    status: str
    first_rank: int | None = None
    capacity: int | None = None
    source_url: str | None = None
    verified_on: date | None = None


@dataclass(frozen=True)
class ProgramRule:
    program_code: str
    accepted_series: frozenset[str]
    selection_method: SelectionMethod
    cutoffs: tuple[Cutoff, ...]


@dataclass(frozen=True)
class StudentProfile:
    bac_series: str
    rank: int

    def __post_init__(self):
        if isinstance(self.rank, bool) or not isinstance(self.rank, int) or self.rank < 1:
            raise ValueError(f"rank must be a whole number >= 1, got {self.rank!r}")


@dataclass(frozen=True)
class EligibilityResult:
    program_code: str
    band: Band
    rank: int | None
    years_used: tuple[int, ...]
    filled_years: tuple[int, ...]
    unfilled_years: tuple[int, ...]
    rank_best: int | None
    rank_worst: int | None
    cutoff_status: str | None
    cutoffs_used: tuple[Cutoff, ...] = ()
    unknown_fill_years: tuple[int, ...] = ()


def _select_cutoffs(cutoffs, series: str, recent_years: int) -> list[Cutoff]:
    """One cutoff per year for the student's series, newest `recent_years` years, oldest first."""
    if recent_years <= 0:  # [-0:] would silently take every year
        raise ValueError(f"recent_years must be >= 1, got {recent_years}")
    by_year = {c.year: c for c in cutoffs if c.bac_series == series}
    return [by_year[y] for y in sorted(by_year)[-recent_years:]]


def _band(rank: int, lo: int, hi: int, all_filled: bool, pct: float, minimum: int) -> Band:
    if not all_filled:  # an unfilled or unknown-fill year never makes anyone "unlikely"
        return Band.likely if rank <= lo else Band.borderline
    if lo == hi:  # a single distinct value, every year filled: +/- margin
        margin = max(minimum, math.ceil(round(pct * lo, 9)))
        if abs(rank - lo) <= margin:
            return Band.borderline
        return Band.likely if rank < lo else Band.unlikely
    if rank <= lo:
        return Band.likely
    if rank <= hi:
        return Band.borderline
    return Band.unlikely


def _evaluate_one(profile, rule, recent_years, pct, minimum) -> EligibilityResult | None:
    if profile.bac_series not in rule.accepted_series:
        return None

    def result(band, used=(), filled=(), unfilled=(), unknown=(), best=None, worst=None, status=None):
        return EligibilityResult(rule.program_code, band, profile.rank, tuple(c.year for c in used),
                                 tuple(c.year for c in filled), tuple(c.year for c in unfilled),
                                 best, worst, status, tuple(used), tuple(c.year for c in unknown))

    if rule.selection_method in (SelectionMethod.exam, SelectionMethod.dossier):
        return result(Band.eligible_to_apply)

    used = _select_cutoffs(rule.cutoffs, profile.bac_series, recent_years)
    if not used:
        return result(Band.eligible_no_history)

    filled = [c for c in used if c.is_full is True]
    unfilled = [c for c in used if c.is_full is False]
    unknown = [c for c in used if c.is_full is None]
    status = "estimate" if any(c.status == "estimate" for c in used) else used[-1].status
    limiting = filled + unknown  # an unknown year may have filled: its last rank limits "likely"
    if not limiting:
        return result(Band.likely, used, filled, unfilled, unknown, status=status)
    values = [c.last_rank for c in limiting]
    lo, hi = min(values), max(values)
    all_filled = not unfilled and not unknown
    band = _band(profile.rank, lo, hi, all_filled, pct, minimum)
    return result(band, used, filled, unfilled, unknown, lo, hi if all_filled else None, status)


def _sort_key(r: EligibilityResult):
    gap = (0, 0) if r.rank_best is None else (1, r.rank - r.rank_best)
    return (_BAND_ORDER.index(r.band), *gap, r.program_code)


def evaluate(
    profile: StudentProfile,
    rules: list[ProgramRule],
    recent_years: int = 3,
    single_value_margin_pct: float = 0.10,
    single_value_margin_min: int = 5,
) -> list[EligibilityResult]:
    if recent_years <= 0:
        raise ValueError(f"recent_years must be >= 1, got {recent_years}")
    results = [_evaluate_one(profile, r, recent_years, single_value_margin_pct, single_value_margin_min)
               for r in rules]
    return sorted((r for r in results if r is not None), key=_sort_key)

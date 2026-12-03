import pytest

from app.orientation.engine import (
    Band, Cutoff, ProgramRule, SelectionMethod, StudentProfile, evaluate,
)
from app.orientation.rank import parse_rank


def rule(code, series="M;SN", method="bac_ranking", cutoffs=()):
    """cutoffs: (year, series, last_rank, is_full, status)."""
    return ProgramRule(
        program_code=code,
        accepted_series=frozenset(series.split(";")),
        selection_method=SelectionMethod(method),
        cutoffs=tuple(Cutoff(*c) for c in cutoffs),
    )


def student(rank, series="SN"):
    return StudentProfile(series, rank)


def one(profile, r, **kw):
    res = evaluate(profile, [r], **kw)
    assert len(res) == 1
    return res[0]


def filled(*pairs, series="SN", status="official"):
    return [(y, series, v, True, status) for y, v in pairs]


F3 = filled((2024, 400), (2025, 450), (2026, 445))


def test_wrong_series_excluded():
    assert evaluate(student(10, "LO"), [rule("A", cutoffs=F3)]) == []


def test_filled_years_bands():
    r = one(student(400), rule("A", cutoffs=F3))
    assert r.band == Band.likely
    assert (r.rank_best, r.rank_worst) == (400, 450)
    assert r.years_used == (2024, 2025, 2026)
    assert r.filled_years == (2024, 2025, 2026) and r.unfilled_years == ()
    assert r.rank == 400
    assert one(student(420), rule("A", cutoffs=F3)).band == Band.borderline
    assert one(student(450), rule("A", cutoffs=F3)).band == Band.borderline
    assert one(student(451), rule("A", cutoffs=F3)).band == Band.unlikely


def test_unfilled_year_not_limiting():
    cuts = [(2025, "SN", 300, True, "official"), (2026, "SN", 500, False, "official")]
    r = rule("A", cutoffs=cuts)
    assert one(student(300), r).band == Band.likely
    assert one(student(301), r).band == Band.borderline
    res = one(student(5000), r)
    assert res.band == Band.borderline
    assert res.rank_worst is None and res.rank_best == 300
    assert res.unfilled_years == (2026,) and res.filled_years == (2025,)


def test_never_filled_is_likely():
    cuts = [(y, "SN", 500, False, "official") for y in (2024, 2025, 2026)]
    res = one(student(99999), rule("A", cutoffs=cuts))
    assert res.band == Band.likely
    assert res.rank_best is None and res.rank_worst is None
    assert res.unfilled_years == (2024, 2025, 2026)


def test_single_value_margin():
    r = rule("A", cutoffs=filled((2026, 445)))
    assert one(student(400), r).band == Band.borderline
    assert one(student(399), r).band == Band.likely
    assert one(student(490), r).band == Band.borderline
    assert one(student(491), r).band == Band.unlikely
    small = rule("A", cutoffs=filled((2026, 12)))
    assert one(student(17), small).band == Band.borderline
    assert one(student(18), small).band == Band.unlikely
    assert one(student(6), small).band == Band.likely


def test_only_three_most_recent_years():
    cuts = filled((2022, 10), (2023, 20), (2024, 400), (2025, 450), (2026, 445))
    r = one(student(400), rule("A", cutoffs=cuts))
    assert r.years_used == (2024, 2025, 2026)
    assert r.band == Band.likely


def test_series_specific_only():
    r = one(student(100, "SN"), rule("A", cutoffs=filled((2026, 445), series="M")))
    assert r.band == Band.eligible_no_history
    assert r.years_used == ()
    assert r.rank_best is None


def test_exam_program_eligible_to_apply():
    r = one(student(100), rule("A", method="exam"))
    assert r.band == Band.eligible_to_apply


def test_cutoff_status_estimate_if_any_estimate():
    cuts = [(2024, "SN", 400, True, "official"), (2025, "SN", 450, True, "estimate"),
            (2026, "SN", 445, True, "official")]
    assert one(student(420), rule("A", cutoffs=cuts)).cutoff_status == "estimate"
    assert one(student(420), rule("A", cutoffs=F3)).cutoff_status == "official"


def test_ordering():
    rules = [
        rule("UNL", cutoffs=filled((2026, 100))),
        rule("NOH", cutoffs=[]),
        rule("EXAM", method="exam"),
        rule("BORD", cutoffs=filled((2024, 400), (2025, 600))),
        rule("LIKELY_FAR", cutoffs=filled((2026, 5000))),
        rule("LIKELY_NEAR", cutoffs=filled((2026, 800))),
        rule("LIKELY_NEVER", cutoffs=[(2026, "SN", 1, False, "official")]),
    ]
    res = evaluate(student(500), rules)
    assert [(r.program_code, r.band) for r in res] == [
        ("LIKELY_NEVER", Band.likely),   # rank_best None first
        ("LIKELY_FAR", Band.likely),     # rank - rank_best = -4500 (most room first)
        ("LIKELY_NEAR", Band.likely),
        ("BORD", Band.borderline),
        ("EXAM", Band.eligible_to_apply),
        ("NOH", Band.eligible_no_history),
        ("UNL", Band.unlikely),
    ]


def test_rank_must_be_positive():
    with pytest.raises(ValueError):
        StudentProfile("SN", 0)


def test_parse_rank():
    assert parse_rank("1 234") == 1234
    assert parse_rank(1234) == 1234
    assert parse_rank(" 12 ") == 12
    for bad in ("12.5", "0", "", "  ", True, None, "abc", -3, "-3", 12.5):
        with pytest.raises(ValueError):
            parse_rank(bad)


# --- unknown fill (is_full None: capacity not published, spec amendment 2026-12-03b) ---

def unknown(*pairs, series="SN", status="draft"):
    return [(y, series, v, None, status) for y, v in pairs]


def test_unfilled_plus_unknown_year():
    """2026 did not fill at 3251; 2025's fill is unknown at 2444."""
    r = rule("A", cutoffs=[(2026, "SN", 3251, False, "draft"), *unknown((2025, 2444))])
    res = one(student(2444), r)
    assert res.band == Band.likely
    assert (res.rank_best, res.rank_worst) == (2444, None)
    assert res.filled_years == () and res.unfilled_years == (2026,) and res.unknown_fill_years == (2025,)
    assert res.years_used == (2025, 2026)
    assert one(student(3000), r).band == Band.borderline
    assert one(student(99999), r).band == Band.borderline  # never unlikely


def test_all_years_unknown():
    r = rule("A", cutoffs=unknown((2024, 800), (2025, 600), (2026, 700)))
    res = one(student(600), r)
    assert res.band == Band.likely
    assert (res.rank_best, res.rank_worst) == (600, None)
    assert res.unknown_fill_years == (2024, 2025, 2026) and res.filled_years == () and res.unfilled_years == ()
    assert one(student(601), r).band == Band.borderline
    assert one(student(99999), r).band == Band.borderline


def test_filled_and_unknown_years_have_no_worst():
    r = rule("A", cutoffs=[*filled((2024, 400), (2026, 450)), *unknown((2025, 300))])
    res = one(student(99999), r)
    assert res.band == Band.borderline  # an unknown year may not have filled: not unlikely
    assert (res.rank_best, res.rank_worst) == (300, None)
    assert res.filled_years == (2024, 2026) and res.unknown_fill_years == (2025,)
    assert one(student(300), r).band == Band.likely
    assert one(student(420), r).band == Band.borderline


def test_single_value_margin_not_used_with_unknown_year():
    """Filled 445 plus unknown 445: one distinct value, but not every year filled."""
    r = rule("A", cutoffs=[*filled((2026, 445)), *unknown((2025, 445))])
    assert one(student(445), r).band == Band.likely   # with the margin it would be borderline
    assert one(student(440), r).band == Band.likely   # with the margin it would be borderline
    assert one(student(446), r).band == Band.borderline
    assert one(student(491), r).band == Band.borderline  # with the margin it would be unlikely
    only = rule("A", cutoffs=unknown((2026, 445)))
    assert one(student(440), only).band == Band.likely
    assert one(student(491), only).band == Band.borderline


def test_filled_unfilled_years_default_no_unknown():
    assert one(student(400), rule("A", cutoffs=F3)).unknown_fill_years == ()


@pytest.mark.parametrize("recent_years", [0, -1])
def test_recent_years_must_be_positive(recent_years):
    with pytest.raises(ValueError):
        evaluate(student(400), [rule("A", cutoffs=F3)], recent_years=recent_years)
    with pytest.raises(ValueError):
        evaluate(student(400), [], recent_years=recent_years)

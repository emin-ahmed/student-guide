import pytest

from app.orientation.engine import (
    Band, Cutoff, ProgramRule, SelectionMethod, StudentProfile, compute_score, evaluate,
)

C3 = [(2023, 12.0, "official", None), (2024, 12.8, "official", None), (2025, 12.4, "official", None)]


def rule(code, series="C;D", method="bac_ranking", weights=None, min_avg=None, cutoffs=()):
    return ProgramRule(
        program_code=code,
        accepted_series=frozenset(series.split(";")),
        selection_method=SelectionMethod(method),
        weights=weights or {"moyenne": 1},
        min_average=min_avg,
        cutoffs=tuple(Cutoff(*c) for c in cutoffs),
    )


def student(avg, series="C", **extra):
    return StudentProfile(series, {"moyenne": avg, **extra})


def one(profile, r, **kw):
    res = evaluate(profile, [r], **kw)
    assert len(res) == 1
    return res[0]


def test_wrong_series_excluded():
    assert evaluate(student(15, "LM"), [rule("A", cutoffs=C3)]) == []


def test_below_min_average_excluded():
    assert evaluate(student(9.5), [rule("A", min_avg=10)]) == []


def test_likely_at_or_above_highest():
    r = one(student(12.8), rule("A", cutoffs=C3))
    assert r.band == Band.likely
    assert (r.cutoff_min, r.cutoff_max) == (12.0, 12.8)
    assert r.years_used == (2023, 2024, 2025)
    assert r.score == 12.8


def test_borderline_between_years():
    assert one(student(12.3), rule("A", cutoffs=C3)).band == Band.borderline


def test_unlikely_below_lowest():
    assert one(student(11.9), rule("A", cutoffs=C3)).band == Band.unlikely


def test_exactly_on_lowest_is_borderline():
    assert one(student(12.0), rule("A", cutoffs=C3)).band == Band.borderline


@pytest.mark.parametrize("score,band", [
    (12.5, Band.borderline), (12.51, Band.likely), (11.5, Band.borderline), (11.49, Band.unlikely),
])
def test_single_year_margin(score, band):
    assert one(student(score), rule("A", cutoffs=[(2025, 12.0, "official", None)])).band == band


def test_equal_cutoffs_across_years_use_margin():
    cs = [(2024, 12.0, "official", None), (2025, 12.0, "official", None)]
    assert one(student(12.4), rule("A", cutoffs=cs)).band == Band.borderline
    assert one(student(12.6), rule("A", cutoffs=cs)).band == Band.likely


def test_only_three_most_recent_years():
    cs = [(y, 12.0, "official", None) for y in range(2020, 2026)]
    assert one(student(12), rule("A", cutoffs=cs)).years_used == (2023, 2024, 2025)


def test_series_specific_cutoff_preferred():
    cs = [(2025, 12.0, "official", None), (2025, 13.0, "official", "D")]
    d = one(student(13.0, "D"), rule("A", cutoffs=cs))
    assert d.cutoff_max == 13.0 and d.years_used == (2025,)
    c = one(student(13.0, "C"), rule("A", cutoffs=cs))
    assert c.cutoff_max == 12.0


def test_other_series_cutoff_ignored():
    cs = [(2025, 15.0, "official", "D")]
    r = one(student(12.0, "C"), rule("A", cutoffs=cs))
    assert r.band == Band.eligible_no_history and r.cutoff_status is None


def test_no_history():
    r = one(student(12), rule("A"))
    assert r.band == Band.eligible_no_history and r.score == 12.0
    assert r.years_used == () and r.cutoff_status is None


def test_exam_program():
    r = one(student(12), rule("A", method="exam", cutoffs=C3))
    assert r.band == Band.eligible_to_apply and r.score is None


def test_dossier_program():
    assert one(student(12), rule("A", method="dossier")).band == Band.eligible_to_apply


def test_open_program():
    assert one(student(12), rule("A", method="open")).band == Band.eligible_no_history
    assert one(student(15), rule("A", method="open", cutoffs=C3)).band == Band.likely


def test_missing_subject_grade():
    rules = [rule("A", weights={"moyenne": 1, "math": 2}), rule("B", cutoffs=C3)]
    res = evaluate(student(12.8), rules)
    by = {r.program_code: r for r in res}
    assert by["A"].band == Band.missing_grades
    assert by["A"].missing_grades == ("math",)
    assert by["A"].score is None and by["A"].years_used == ()
    assert by["B"].band == Band.likely


def test_weighted_score_used_for_band():
    r = one(student(10, math=15), rule("A", weights={"moyenne": 1, "math": 2}, cutoffs=[(2025, 13.0, "official", None)]))
    assert r.score == 13.33 and r.band == Band.borderline


def test_cutoff_status_estimate_if_any_estimate():
    cs = [(2023, 12.0, "official", None), (2024, 12.8, "estimate", None)]
    assert one(student(12.4), rule("A", cutoffs=cs)).cutoff_status == "estimate"
    assert one(student(12.4), rule("A", cutoffs=C3)).cutoff_status == "official"


def test_ordering():
    rules = [
        rule("MISS", weights={"moyenne": 1, "math": 1}),
        rule("UNL", cutoffs=[(2025, 15.0, "official", None)]),
        rule("NOH"),
        rule("EXAM", method="exam"),
        rule("BORD", cutoffs=[(2024, 12.0, "official", None), (2025, 13.5, "official", None)]),
        rule("LIK2", cutoffs=[(2025, 12.5, "official", None), (2024, 11.0, "official", None)]),
        rule("LIK1", cutoffs=[(2025, 11.0, "official", None)]),
    ]
    res = evaluate(student(13.0), rules)
    assert [r.program_code for r in res] == ["LIK1", "LIK2", "BORD", "EXAM", "NOH", "UNL", "MISS"]


def test_grade_out_of_range():
    with pytest.raises(ValueError):
        StudentProfile("C", {"moyenne": 21})
    with pytest.raises(ValueError):
        StudentProfile("C", {"moyenne": 12, "math": -1})


def test_moyenne_required():
    with pytest.raises(ValueError):
        StudentProfile("C", {"math": 12})


def test_compute_score():
    assert compute_score({"moyenne": 1, "math": 2}, {"moyenne": 12, "math": 15}) == 14.0


def test_cutoffs_used_populated_for_banded_results():
    cs = [(2023, 12.0, "official", None, "https://x/1", "2026-01-01"), (2024, 13.0, "estimate", None, "https://x/2", None)]
    r = one(student(12.5), rule("A", cutoffs=cs))
    assert [(c.year, c.source_url, c.verified_on, c.status) for c in r.cutoffs_used] == [
        (2023, "https://x/1", "2026-01-01", "official"), (2024, "https://x/2", None, "estimate")]
    assert one(student(12.5), rule("A", cutoffs=[])).cutoffs_used == ()

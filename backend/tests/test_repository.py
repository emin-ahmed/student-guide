from pathlib import Path

import pytest

from sqlalchemy import select

from app.catalog.importer import import_catalog
from app.catalog.repository import (
    VISIBLE_STATUSES, find_procedures, get_programs, institution_contacts, list_bac_series, load_rules,
    query_programs,
)
from app.db.models import AdmissionRule, CutoffHistory, Institution, Procedure, Program
from app.orientation.engine import SelectionMethod

FIXTURES = Path(__file__).parent / "fixtures" / "catalog"


def loaded(db):
    assert import_catalog(db, FIXTURES).errors == []


def test_visible_statuses():
    assert VISIBLE_STATUSES == ("official", "estimate")


def test_drafts_invisible_everywhere(db):
    loaded(db)
    codes = {p.code for p in query_programs(db, limit=100)}
    assert "PA3" not in codes and codes == {"PA1", "PA2", "PB1"}
    assert "PA3" not in get_programs(db, ["PA1", "PA3"])
    names = {p.code for p in find_procedures(db, "bourse")}
    assert names == set()
    assert find_procedures(db, "brouillon") == []


def test_program_under_draft_institution_hidden(db):
    loaded(db)
    assert "PD1" not in {p.code for p in query_programs(db, limit=100)}
    assert get_programs(db, ["PD1"]) == {}
    assert "PD1" not in {r.program_code for r in load_rules(db)}


def test_program_hidden_when_institution_demoted(db):
    loaded(db)
    db.scalar(select(Institution).where(Institution.code == "TA")).status = "draft"
    db.flush()
    assert {p.code for p in query_programs(db, limit=100)} == {"PB1"}
    assert {r.program_code for r in load_rules(db)} == {"PB1"}
    assert find_procedures(db, "inscription") == []
    assert [p.code for p in find_procedures(db, "equivalence")] == ["PR2"]  # ministry-level


def test_query_filters(db):
    loaded(db)
    assert [p.code for p in query_programs(db, institution_code="TB")] == ["PB1"]
    assert [p.code for p in query_programs(db, degree_level="master")] == ["PB1"]
    assert [p.code for p in query_programs(db, text="alpha")] == ["PA1"]
    assert [p.code for p in query_programs(db, text="ألفا")] == ["PA1"]
    assert len(query_programs(db, limit=2)) == 2
    view = get_programs(db, ["PA1"])["PA1"]
    assert view.institution_name_fr == "Institut Test A"
    assert view.annual_fee_mru == 5000 and view.status == "official"


def test_official_rule_ignores_draft_cutoffs(db):
    loaded(db)
    rules = {r.program_code: r for r in load_rules(db)}
    assert set(rules) == {"PA1", "PA2", "PB1"}
    rule = rules["PA1"]
    assert rule.accepted_series == frozenset({"D", "C"})
    assert rule.selection_method is SelectionMethod.bac_ranking
    assert sorted((c.year, c.bac_series, c.last_rank, c.first_rank, c.capacity, c.is_full)
                  for c in rule.cutoffs) == [
        (2022, "D", 430, None, 120, True), (2023, "D", 450, 1, 120, True)]  # the 2024 draft cutoff is excluded
    assert rule.cutoffs[1].source_url == "https://a.example.test/c1"
    assert rule.cutoffs[1].verified_on.isoformat() == "2026-01-15"


def test_draft_rule_not_used(db):
    loaded(db)
    db.scalar(select(AdmissionRule).join(Program).where(Program.code == "PA2")).status = "draft"
    db.flush()
    assert {r.program_code for r in load_rules(db)} == {"PA1", "PB1"}


def test_estimate_cutoff_visible(db):
    loaded(db)
    c = db.scalar(select(CutoffHistory).where(CutoffHistory.year == 2024))
    c.status, c.basis = "estimate", "fictive"
    db.flush()
    rule = next(r for r in load_rules(db) if r.program_code == "PA1")
    assert {(c.year, c.status) for c in rule.cutoffs} == {
        (2022, "official"), (2023, "official"), (2024, "estimate")}


def test_find_procedures_matches_arabic_variants(db):
    loaded(db)
    found = find_procedures(db, "التسجيل فى الجامعه")
    assert [p.code for p in found] == ["PR1"]
    assert found[0].steps_fr == ["Créer un compte", "Déposer le dossier"]
    assert found[0].documents_ar == ["شهادة الميلاد", "صورة"]
    assert [p.code for p in find_procedures(db, "Inscription", institution_code="TA")] == ["PR1"]
    assert find_procedures(db, "Inscription", institution_code="TB") == []


def test_list_series(db):
    loaded(db)
    assert list_bac_series(db) == ["A", "C", "D"]


def test_draft_program_cutoffs_not_loaded(db):
    loaded(db)
    db.scalar(select(Program).where(Program.code == "PA1")).status = "draft"
    db.flush()
    assert "PA1" not in {r.program_code for r in load_rules(db)}


def test_institution_contacts_visible_only(db):
    loaded(db)
    got = institution_contacts(db, ["TA", "TB", "TD", "NOPE"])
    assert set(got) == {"TA", "TB"}  # draft and unknown omitted
    assert got["TA"] == {"name_fr": "Institut Test A", "name_ar": "معهد الاختبار أ",
                         "website": "https://a.example.test", "contact_phone": None,
                         "contact_email": None}
    assert institution_contacts(db, []) == {}


@pytest.mark.parametrize("question", [
    "التسجيل في الجامعة", "كيف يتم التسجيل في الجامعة؟",
    "inscription à l'université", "Comment faire mon inscription à l'université ?"])
def test_find_procedures_matches_any_content_token(db, question):
    assert import_catalog(db, FIXTURES).errors == []
    assert [p.code for p in find_procedures(db, question)] == ["PR1"]


def test_find_procedures_ranks_by_matched_tokens(db):
    assert import_catalog(db, FIXTURES).errors == []
    # "diplome" matches PR2 only, "inscription" and "universite" match PR1: PR1 first
    assert [p.code for p in find_procedures(db, "inscription université diplôme")] == ["PR1", "PR2"]
    assert [p.code for p in find_procedures(db, "équivalence du diplôme ou inscription")] == ["PR2", "PR1"]
    assert find_procedures(db, "le la de") != []  # stopwords only: no filter


def test_query_programs_text_matches_any_token(db):
    assert import_catalog(db, FIXTURES).errors == []
    assert {p.code for p in query_programs(db, text="licence pour les étudiants")} >= {"PA1"}
    assert query_programs(db, text="astronomie") == []

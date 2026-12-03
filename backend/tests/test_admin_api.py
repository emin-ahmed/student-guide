from datetime import date

import pytest
from fastapi.testclient import TestClient

from app.api import chat as chat_api
from app.api import orientation as orientation_api
from app.agent.brain import Brain
from app.catalog.importer import import_catalog
from app.db.models import CutoffHistory, Program
from app.main import app
from app.sessions import SessionStore
from conftest import FakeAnthropic, text_response
from test_tools import FIXTURES

KEY = {"X-Admin-Key": "admin-test-key"}
ESTIMATE_MSG = "An estimate needs a basis (where the figure comes from)."


@pytest.fixture
def api(db, fake_embedder, monkeypatch):
    assert import_catalog(db, FIXTURES).errors == []
    store = SessionStore()
    monkeypatch.setattr(orientation_api, "sessions", store)
    monkeypatch.setattr(chat_api, "sessions", store)
    ai = FakeAnthropic()
    ai.responses.extend(text_response('{"order": [], "reasons": {}}') for _ in range(4))
    app.dependency_overrides[chat_api.get_brain] = lambda: Brain(ai)
    app.dependency_overrides[chat_api.get_db] = lambda: db
    app.dependency_overrides[chat_api.get_embedder_dep] = lambda: fake_embedder
    yield TestClient(app)
    app.dependency_overrides.clear()


def cutoff(db, code="PA1", year=2023):
    return (db.query(CutoffHistory).join(Program, CutoffHistory.program_id == Program.id)
            .filter(Program.code == code, CutoffHistory.year == year).one())


def test_requires_key(api, monkeypatch):
    assert api.get("/api/admin/entries?table=programs").status_code == 401
    assert api.get("/api/admin/entries?table=programs", headers={"X-Admin-Key": "nope"}).status_code == 401
    assert api.patch("/api/admin/programs/1", json={"status": "official"}).status_code == 401
    assert api.get("/api/admin/entries?table=programs", headers=KEY).status_code == 200


@pytest.mark.parametrize("configured", ["", "change-me"])
def test_unconfigured_server_rejects_every_key(api, monkeypatch, configured):
    from app.config import settings
    monkeypatch.setattr(settings, "admin_api_key", configured)
    assert api.get("/api/admin/entries?table=programs", headers={"X-Admin-Key": configured}).status_code == 401


def test_list_drafts(api, db):
    r = api.get("/api/admin/entries?table=cutoffs&status=draft", headers=KEY)
    assert r.status_code == 200
    rows = r.json()
    assert [x["label"] for x in rows] == ["PA1 2024 D"]
    row = rows[0]
    assert row["status"] == "draft" and row["verified_on"] is None and row["source_url"] is None
    assert row["last_admitted_rank"] == 200 and row["is_full"] is False and "id" in row and "basis" in row
    labels = [x["label"] for x in api.get("/api/admin/entries?table=cutoffs", headers=KEY).json()]
    assert labels == sorted(labels) and "PA1 2022 D" in labels
    assert api.get("/api/admin/entries?table=cutoffs&status=bogus", headers=KEY).status_code == 422


def test_approve_sets_verified_on(api, db):
    row = cutoff(db, year=2024)
    r = api.patch(f"/api/admin/cutoffs/{row.id}", json={"status": "official", "source_url": "https://s.example.test/x"},
                  headers=KEY)
    assert r.status_code == 200
    assert r.json()["status"] == "official" and r.json()["verified_on"] == date.today().isoformat()
    db.expire_all()
    assert cutoff(db, year=2024).status == "official"


def test_estimate_without_basis_422(api, db):
    row = cutoff(db, year=2024)
    r = api.patch(f"/api/admin/cutoffs/{row.id}", json={"status": "estimate"}, headers=KEY)
    assert r.status_code == 422 and ESTIMATE_MSG in r.text
    db.expire_all()
    assert cutoff(db, year=2024).status == "draft"
    ok = api.patch(f"/api/admin/cutoffs/{row.id}",
                   json={"status": "estimate", "basis": "Average of 2022-2023",
                         "source_url": "https://s.example.test/x"}, headers=KEY)
    assert ok.status_code == 200 and ok.json()["basis"] == "Average of 2022-2023"


def test_edit_cutoff_rank_and_status_changes_orientation(api, db):
    row = cutoff(db)
    row.status, row.basis, row.last_admitted_rank = "estimate", "guess", 300
    db.commit()
    body = {"session_id": "session-0001", "bac_series": "D", "lang": "fr", "rank": "440"}

    def pa1():
        return next(x for x in api.post("/api/orientation", json=body).json()["results"]
                    if x["code"] == "PA1")

    before = pa1()
    assert before["cutoff_status"] == "estimate" and before["band"] == "unlikely"
    r = api.patch(f"/api/admin/cutoffs/{row.id}",
                  json={"status": "official", "last_admitted_rank": 460, "capacity": 99, "is_full": True,
                        "first_admitted_rank": 2}, headers=KEY)
    assert r.status_code == 200 and r.json()["last_admitted_rank"] == 460
    assert (r.json()["capacity"], r.json()["first_admitted_rank"], r.json()["is_full"]) == (99, 2, True)
    after = pa1()
    assert after["cutoff_status"] == "official"
    assert after["band"] == "borderline"


def test_unfilled_edit_makes_year_non_limiting(api, db):
    row = cutoff(db)  # 2023, last rank 450
    assert api.patch(f"/api/admin/cutoffs/{row.id}", json={"is_full": False}, headers=KEY).status_code == 200
    db.expire_all()
    assert cutoff(db).is_full is False


def test_unknown_fill_listed_and_set_by_admin(api, db):
    """is_full NULL (fill unknown) is listed as null; null in a PATCH keeps it; true/false sets it."""
    row = cutoff(db)
    row.is_full, row.capacity = None, None
    db.commit()
    listed = next(x for x in api.get("/api/admin/entries?table=cutoffs", headers=KEY).json() if x["id"] == row.id)
    assert listed["is_full"] is None and listed["capacity"] is None
    r = api.patch(f"/api/admin/cutoffs/{row.id}", json={"is_full": None, "basis": "vu"}, headers=KEY)
    assert r.status_code == 200 and r.json()["is_full"] is None and r.json()["basis"] == "vu"
    r = api.patch(f"/api/admin/cutoffs/{row.id}", json={"is_full": True}, headers=KEY)
    assert r.status_code == 200 and r.json()["is_full"] is True
    db.expire_all()
    assert cutoff(db).is_full is True


def test_unknown_table_404(api):
    assert api.get("/api/admin/entries?table=nope", headers=KEY).status_code == 404
    assert api.patch("/api/admin/nope/1", json={"status": "official"}, headers=KEY).status_code == 404
    assert api.patch("/api/admin/programs/99999", json={"status": "official"}, headers=KEY).status_code == 404


@pytest.mark.parametrize("field", ["last_admitted_rank", "first_admitted_rank", "capacity", "is_full"])
def test_rank_fields_rejected_on_programs(api, db, field):
    pid = db.query(Program).first().id
    r = api.patch(f"/api/admin/programs/{pid}", json={field: 10 if field != "is_full" else True}, headers=KEY)
    assert r.status_code == 422


@pytest.mark.parametrize("body", [{"name_fr": "x"}, {"status": "bogus"}, {"last_admitted_score": 12},
                                  {"last_admitted_rank": 0}, {"last_admitted_rank": -1},
                                  {"last_admitted_rank": "nan"}, {"last_admitted_rank": 12.5},
                                  {"capacity": -1}, {"first_admitted_rank": 0}, {"is_full": "maybe"},
                                  {"first_admitted_rank": 9999}])  # first > last (450)
def test_bad_patch_bodies_422(api, db, body):
    row = cutoff(db)
    assert api.patch(f"/api/admin/cutoffs/{row.id}", json=body, headers=KEY).status_code == 422
    db.expire_all()
    assert cutoff(db).last_admitted_rank == 450


def test_back_to_draft_keeps_verified_on(api, db):
    row = cutoff(db)
    before = row.verified_on.isoformat()
    r = api.patch(f"/api/admin/cutoffs/{row.id}", json={"status": "draft"}, headers=KEY)
    assert r.status_code == 200 and r.json()["verified_on"] == before


@pytest.mark.parametrize("table", ["institutions", "programs", "admission_rules", "cutoffs",
                                   "procedures", "documents"])
def test_every_table_lists(api, table):
    r = api.get(f"/api/admin/entries?table={table}", headers=KEY)
    assert r.status_code == 200
    assert all(x["label"] for x in r.json())


NEEDS_SOURCE = "An approved entry needs a source link (http or https)."


def test_approval_needs_source(api, db):
    row = cutoff(db, year=2024)
    r = api.patch(f"/api/admin/cutoffs/{row.id}", json={"status": "official"}, headers=KEY)
    assert r.status_code == 422 and NEEDS_SOURCE in r.text
    db.expire_all()
    assert cutoff(db, year=2024).status == "draft" and cutoff(db, year=2024).verified_on is None
    r = api.patch(f"/api/admin/cutoffs/{row.id}",
                  json={"status": "official", "source_url": "http://s.example.test"}, headers=KEY)
    assert r.status_code == 200


def test_non_http_source_rejected(api, db):
    row = cutoff(db, year=2024)
    r = api.patch(f"/api/admin/cutoffs/{row.id}", json={"source_url": "ftp://x"}, headers=KEY)
    assert r.status_code == 422 and NEEDS_SOURCE in r.text


def test_blocked_by_lists_hidden_parents(api, db):
    prog = db.query(Program).filter_by(code="PA1").one()
    prog.status = "draft"
    db.commit()
    row = cutoff(db)
    got = api.get("/api/admin/entries?table=cutoffs", headers=KEY).json()
    assert next(x for x in got if x["id"] == row.id)["blocked_by"] == ["PA1"]
    r = api.patch(f"/api/admin/programs/{prog.id}",
                  json={"status": "official", "source_url": "https://s.example.test/p"}, headers=KEY)
    assert r.status_code == 200 and r.json()["blocked_by"] == []
    got = api.get("/api/admin/entries?table=cutoffs", headers=KEY).json()
    assert next(x for x in got if x["id"] == row.id)["blocked_by"] == []
    inst = api.get("/api/admin/entries?table=institutions", headers=KEY).json()
    assert all(x["blocked_by"] == [] for x in inst)

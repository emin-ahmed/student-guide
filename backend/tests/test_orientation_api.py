import json

import anthropic
import httpx
import pytest
from fastapi.testclient import TestClient

from app.agent.brain import Brain
from app.agent.tools import ToolContext, run_tool
from app.api import chat as chat_api
from app.api import orientation as orientation_api
from app.catalog import repository as repo
from app.catalog.importer import import_catalog
from app.main import app
from app.orientation.engine import Band, EligibilityResult, StudentProfile, evaluate
from app.sessions import SessionStore
from conftest import FakeAnthropic, text_response
from test_tools import FIXTURES

SID = "session-0001"
RANK = 400  # series D: PA1 likely (best past last rank 430), PA2 eligible_to_apply
FR_DISCLAIMER = ("Basé sur les résultats de 2022–2023. "
                 "Le seuil de cette année dépend des choix des étudiants de cette année.")


@pytest.fixture
def api(db, fake_embedder, monkeypatch):
    assert import_catalog(db, FIXTURES).errors == []
    ai = FakeAnthropic()
    store = SessionStore()
    monkeypatch.setattr(orientation_api, "sessions", store)
    monkeypatch.setattr(chat_api, "sessions", store)
    app.dependency_overrides[chat_api.get_brain] = lambda: Brain(ai)
    app.dependency_overrides[chat_api.get_db] = lambda: db
    app.dependency_overrides[chat_api.get_embedder_dep] = lambda: fake_embedder
    yield TestClient(app), ai, store
    app.dependency_overrides.clear()


def post(client, rank=None, lang="fr", series="D", interests="", sid=SID):
    return client.post("/api/orientation", json={
        "session_id": sid, "bac_series": series, "rank": RANK if rank is None else rank,
        "interests": interests, "lang": lang})


def ranking(order, reasons=None):
    return text_response(json.dumps({"order": order, "reasons": reasons or {}}))


def codes(r):
    return [x["code"] for x in r.json()["results"]]


def engine_results(db, rank=None):
    profile = StudentProfile("D", rank or RANK)
    return evaluate(profile, repo.load_rules(db))


def test_orientation_returns_engine_bands(api, db):
    client, ai, _ = api
    ai.responses.append(ranking(["PA1", "PA2"], {"PA1": "Bon choix.", "PA2": "Concours."}))
    r = post(client)
    assert r.status_code == 200
    expected = {e.program_code: e for e in engine_results(db)}
    got = {x["code"]: x for x in r.json()["results"]}
    assert set(got) == set(expected) == {"PA1", "PA2"}
    for code, e in expected.items():
        assert got[code]["band"] == e.band.value
        assert got[code]["rank"] == e.rank == RANK
        assert got[code]["rank_best"] == e.rank_best and got[code]["rank_worst"] == e.rank_worst
        assert got[code]["filled_years"] == list(e.filled_years)
        assert got[code]["unfilled_years"] == list(e.unfilled_years)
        assert got[code]["unknown_fill_years"] == list(e.unknown_fill_years) == []
    pa1 = got["PA1"]
    assert pa1["band"] == "likely" and pa1["reason"] == "Bon choix."
    assert pa1["institution_name_fr"] and pa1["program_source_url"] == "https://a.example.test/p1"
    assert {c["year"] for c in pa1["cutoffs"]} == {2022, 2023}
    assert set(pa1["cutoffs"][0]) == {"year", "last_rank", "first_rank", "capacity", "is_full", "status",
                                      "source_url", "verified_on"}
    assert (pa1["rank_best"], pa1["rank_worst"]) == (430, 450)
    assert {c["year"]: c["source_url"] for c in pa1["cutoffs"]} == {
        2022: "https://a.example.test/c2", 2023: "https://a.example.test/c1"}
    assert pa1["institution_contact"]["name_fr"]
    assert r.json()["explanation_available"] is True


def test_orientation_reports_unknown_fill_years(api, db):
    """A cutoff with is_full NULL (capacity not published) is reported as unknown fill."""
    from sqlalchemy import update

    from app.db.models import CutoffHistory
    db.execute(update(CutoffHistory).where(CutoffHistory.year == 2022).values(is_full=None, capacity=None))
    db.flush()
    client, ai, _ = api
    ai.responses.append(ranking(["PA1", "PA2"]))
    for rank, band in ((400, "likely"), (99999, "borderline")):
        r = post(client, rank=rank)
        assert r.status_code == 200
        pa1 = next(x for x in r.json()["results"] if x["code"] == "PA1")
        assert pa1["band"] == band  # never unlikely: 2022 may not have filled
        assert pa1["unknown_fill_years"] == [2022] and pa1["filled_years"] == [2023]
        assert (pa1["rank_best"], pa1["rank_worst"]) == (430, None)
        c = {x["year"]: x for x in pa1["cutoffs"]}
        assert c[2022]["is_full"] is None and c[2022]["capacity"] is None and c[2023]["is_full"] is True
        ai.responses.append(ranking(["PA1", "PA2"]))
    sent = json.loads(ai.calls[0]["messages"][0]["content"])
    assert next(p for p in sent["programs"] if p["code"] == "PA1")["unknown_fill_years"] == [2022]


def test_ranking_cannot_add_ineligible_program(api, db):
    client, ai, _ = api
    ai.responses.append(ranking(["NOT-ELIGIBLE", "PA2", "PA1"]))
    r = post(client)
    assert "NOT-ELIGIBLE" not in codes(r)
    assert len(codes(r)) == len(engine_results(db))


def test_ranking_never_reorders_across_bands(api):
    client, ai, _ = api
    ai.responses.append(ranking(["PA2", "PA1"]))  # model prefers eligible_to_apply over likely
    assert codes(post(client)) == ["PA1", "PA2"]


def test_apply_ranking_reorders_within_band_only():
    def res(code, band):
        return EligibilityResult(code, band, 10, (), (), (), None, None, None)
    results = [res("A", Band.likely), res("B", Band.likely), res("C", Band.unlikely), res("D", Band.unlikely)]
    out = orientation_api.apply_ranking(results, ["D", "B", "C", "A"])
    assert [r.program_code for r in out] == ["B", "A", "D", "C"]


def test_ranking_missing_codes_appended(api):
    client, ai, _ = api
    ai.responses.append(ranking(["PA2"]))
    assert codes(post(client)) == ["PA1", "PA2"]


def test_unparsable_ranking_keeps_engine_order(api):
    client, ai, _ = api
    ai.responses.append(text_response("désolé, pas de JSON"))
    r = post(client)
    assert r.status_code == 200 and codes(r) == ["PA1", "PA2"]
    assert r.json()["explanation_available"] is False


def test_json_embedded_in_prose_is_parsed(api):
    client, ai, _ = api
    ai.responses.append(text_response('Voici : {"order": ["PA1"], "reasons": {"PA1": "ok"}} merci'))
    r = post(client)
    assert r.json()["results"][0]["reason"] == "ok"


@pytest.mark.parametrize("raw", ["1 234", " 1234 ", 1234, "1234"])
def test_rank_with_space_accepted(api, raw):
    client, ai, store = api
    ai.responses.append(ranking([]))
    r = post(client, rank=raw)
    assert r.status_code == 200
    assert store.get(SID).profile == StudentProfile("D", 1234)


@pytest.mark.parametrize("lang,msg", [
    ("fr", "Le rang doit être un nombre entier supérieur ou égal à 1."),
    ("ar", "يجب أن تكون الرتبة عددًا صحيحًا أكبر من أو يساوي 1.")])
@pytest.mark.parametrize("bad", ["0", "-3", "abc", "12.5", "", "  ", 0, "nan", True])
def test_rank_invalid_422_localized(api, lang, msg, bad):
    client, ai, store = api
    r = post(client, rank=bad, lang=lang)
    assert r.status_code == 422 and r.json() == {"detail": msg}, r.text
    assert store.get(SID).profile is None and ai.calls == []


def test_missing_rank_rejected(api):
    client, _, _ = api
    r = client.post("/api/orientation", json={"session_id": SID, "bac_series": "D", "lang": "fr"})
    assert r.status_code == 422


@pytest.mark.parametrize("lang,msg", [("fr", "Série du bac inconnue."), ("ar", "شعبة البكالوريا غير معروفة.")])
def test_unknown_series_422(api, lang, msg):
    client, _, _ = api
    r = post(client, series="ZZ", lang=lang)
    assert r.status_code == 422 and r.json() == {"detail": msg}


def test_ai_down_still_returns_results(api):
    client, ai, _ = api
    ai.responses.append(anthropic.APIConnectionError(request=httpx.Request("POST", "https://x")))
    r = post(client)
    assert r.status_code == 200
    assert codes(r) == ["PA1", "PA2"]
    assert all(x["reason"] is None for x in r.json()["results"])
    assert r.json()["explanation_available"] is False


def test_no_results_does_not_call_ai(api, monkeypatch):
    client, ai, _ = api
    monkeypatch.setattr(orientation_api, "evaluate", lambda profile, rules: [])
    body = post(client).json()
    assert body["results"] == [] and body["explanation_available"] is False and body["disclaimer"] == ""
    assert ai.calls == []


def test_profile_saved_in_session_for_chat(api, db, fake_embedder):
    client, ai, store = api
    ai.responses.append(ranking(["PA1", "PA2"]))
    post(client)
    profile = store.get(SID).profile
    assert profile == StudentProfile("D", RANK)
    out, err = run_tool(ToolContext(session=db, embedder=fake_embedder, profile=profile), "check_eligibility", {})
    assert not err and json.loads(out)["bac_series"] == "D"


def test_disclaimer_years(api):
    client, ai, _ = api
    ai.responses.append(ranking(["PA1", "PA2"]))
    assert post(client).json()["disclaimer"] == FR_DISCLAIMER
    ai.responses.append(ranking(["PA1", "PA2"]))
    ar = post(client, lang="ar").json()["disclaimer"]
    assert ar == "استنادًا إلى نتائج 2022–2023. تعتمد عتبة هذا العام على اختيارات طلاب هذا العام."


def test_single_year_disclaimer():
    assert orientation_api.format_years([2023, 2023]) == "2023"
    assert orientation_api.format_years([]) is None


def test_bac_series_endpoint(api):
    client, _, _ = api
    assert client.get("/api/bac-series").json() == ["A", "C", "D"]


def test_interests_length_limit(api):
    client, _, _ = api
    assert post(client, interests="x" * 501).status_code == 422


def test_interests_and_lang_sent_to_ranker(api):
    client, ai, _ = api
    ai.responses.append(ranking(["PA1", "PA2"]))
    post(client, interests="informatique", lang="ar")
    call = ai.calls[0]
    assert "informatique" in call["messages"][0]["content"] and "Arabic" in call["system"]


def test_claude_order_applied_within_same_band(api, monkeypatch):
    client, ai, _ = api
    same = [EligibilityResult(c, Band.likely, 400, (2023,), (2023,), (), 430, 450, "official") for c in ("PA1", "PA2")]
    monkeypatch.setattr(orientation_api, "evaluate", lambda profile, rules: same)
    ai.responses.append(ranking(["NOT-ELIGIBLE", "PA2", "PA1"]))
    assert codes(post(client)) == ["PA2", "PA1"]


def test_ranking_timeout_returns_engine_order_with_short_budget(api):
    client, ai, _ = api
    ai.responses.append(anthropic.APITimeoutError(request=httpx.Request("POST", "https://x")))
    r = post(client)
    assert r.status_code == 200 and codes(r) == ["PA1", "PA2"]
    assert all(x["reason"] is None for x in r.json()["results"])
    assert ai.options == [{"timeout": 8.0, "max_retries": 0}]


def test_no_reasons_means_no_explanation(api):
    client, ai, _ = api
    ai.responses.append(ranking(["PA1", "PA2"]))
    r = post(client)
    assert r.status_code == 200 and r.json()["explanation_available"] is False


def test_reason_truncated_to_400_chars(api):
    client, ai, _ = api
    ai.responses.append(ranking(["PA1", "PA2"], {"PA1": "é" * 900}))
    reason = post(client).json()["results"][0]["reason"]
    assert len(reason) == 400 and reason.endswith("…")


def test_result_without_visible_program_is_dropped_and_logged(api, monkeypatch, caplog):
    client, ai, _ = api
    real = repo.get_programs
    monkeypatch.setattr(orientation_api.repo, "get_programs",
                        lambda db, codes: {k: v for k, v in real(db, codes).items() if k != "PA2"})
    ai.responses.append(ranking(["PA1"]))
    with caplog.at_level("WARNING", logger="app.api.orientation"):
        r = post(client)
    assert codes(r) == ["PA1"]
    assert any("dropped" in m and "PA2" in m for m in caplog.messages)

import anthropic
import httpx
import pytest
from fastapi.testclient import TestClient

from app.agent.brain import Brain
from app.api import chat as chat_api
from app.main import app
from app.sessions import SessionStore
from conftest import FakeAnthropic, text_response, tool_response
from test_tools import FIXTURES  # noqa: F401
from app.catalog.importer import import_catalog

SID = "session-0001"
FR_503 = "Le service est momentanément indisponible. Réessayez dans quelques instants."
AR_503 = "الخدمة غير متاحة مؤقتًا. حاول مرة أخرى بعد قليل."


@pytest.fixture
def api(db, fake_embedder, monkeypatch):
    assert import_catalog(db, FIXTURES).errors == []
    ai = FakeAnthropic()
    store = SessionStore()
    monkeypatch.setattr(chat_api, "sessions", store)
    app.dependency_overrides[chat_api.get_brain] = lambda: Brain(ai)
    app.dependency_overrides[chat_api.get_db] = lambda: db
    app.dependency_overrides[chat_api.get_embedder_dep] = lambda: fake_embedder
    yield TestClient(app), ai, store
    app.dependency_overrides.clear()


def post(client, message="salut", lang=None, sid=SID):
    return client.post("/api/chat", json={"session_id": sid, "message": message, "lang": lang})


def test_chat_endpoint_roundtrip(api):
    client, ai, store = api
    ai.responses += [tool_response("query_programs", {"institution_code": "TA"}), text_response("Réponse 1"),
                     text_response("Réponse 2")]
    r = post(client, "Quelles filières ?")
    assert r.status_code == 200
    body = r.json()
    assert body["reply"] == "Réponse 1"
    assert body["sources"] and set(body["sources"][0]) == {"title", "url", "status", "verified_on"}
    r2 = post(client, "Merci")
    assert r2.json()["reply"] == "Réponse 2"
    sent = ai.calls[-1]["messages"]
    assert sent == [{"role": "user", "content": "Quelles filières ?"},
                    {"role": "assistant", "content": "Réponse 1"},
                    {"role": "user", "content": "Merci"}]
    assert store.get(SID).history[-1] == {"role": "assistant", "content": "Réponse 2"}


@pytest.mark.parametrize("lang,expected", [("ar", AR_503), ("fr", FR_503), (None, FR_503)])
def test_chat_ai_down_returns_503_localized(api, lang, expected):
    client, ai, store = api
    ai.responses.append(anthropic.APIConnectionError(request=httpx.Request("POST", "https://x")))
    r = post(client, lang=lang)
    assert r.status_code == 503
    assert r.json()["detail"] == expected
    assert store.get(SID).history == []  # failed turn not stored


def test_empty_reply_gets_fallback_and_is_not_stored(api):
    client, ai, store = api
    ai.responses.append(text_response(""))
    r = post(client, lang="ar")
    assert r.status_code == 200
    assert r.json()["reply"] == "لم أتمكن من الإجابة على هذا السؤال. هل يمكنك إعادة صياغته؟"
    assert store.get(SID).history == []


def test_history_capped_at_20_text_turns(api):
    client, ai, store = api
    for i in range(12):
        ai.responses.append(text_response(f"a{i}"))
        post(client, f"q{i}")
    hist = store.get(SID).history
    assert len(hist) == 20
    assert hist[-1] == {"role": "assistant", "content": "a11"}
    assert all(set(m) == {"role", "content"} and isinstance(m["content"], str) for m in hist)


def test_message_too_long_422(api):
    client, _, _ = api
    assert post(client, "x" * 2001).status_code == 422
    assert post(client, "").status_code == 422
    assert post(client, sid="short").status_code == 422
    assert post(client, lang="en").status_code == 422


def test_profile_from_tool_is_kept_in_session(api):
    client, ai, store = api
    ai.responses += [tool_response("check_eligibility", {"bac_series": "D", "rank": "1 234"}),
                     text_response("ok")]
    post(client, "Mes notes")
    profile = store.get(SID).profile
    assert profile is not None and (profile.bac_series, profile.rank) == ("D", 1234)


@pytest.mark.parametrize("lang,expected", [("ar", "لم أتمكن من الإجابة على هذا السؤال. هل يمكنك إعادة صياغته؟"),
                                           ("fr", "Je n'ai pas pu répondre à cette question. Pouvez-vous la reformuler ?")])
def test_refusal_gets_localized_fallback_and_is_not_stored(api, lang, expected):
    from conftest import refusal_response
    client, ai, store = api
    ai.responses += [tool_response("query_programs", {"institution_code": "TA"}), refusal_response()]
    r = post(client, lang=lang)
    assert r.status_code == 200 and r.json() == {"reply": expected, "sources": []}
    assert store.get(SID).history == []


def test_api_status_error_returns_503_localized(api):
    import httpx2
    client, ai, store = api
    req = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
    ai.responses.append(anthropic.InternalServerError("overloaded", response=httpx2.Response(529, request=req),
                                                      body=None))
    r = post(client, lang="ar")
    assert r.status_code == 503 and r.json()["detail"] == AR_503
    assert store.get(SID).history == []


def test_chat_works_when_embedding_model_is_missing(api):
    """The real dependency (no override): the model is loaded lazily inside search_documents only."""
    from app.retrieval.embed import LazyEmbedder

    def missing_model():
        raise OSError("bge-m3 not downloaded")

    client, ai, _ = api
    app.dependency_overrides[chat_api.get_embedder_dep] = lambda: LazyEmbedder(loader=missing_model)
    ai.responses += [tool_response("search_documents", {"query": "frais"}, "t1"),
                     tool_response("query_programs", {"institution_code": "TA"}, "t2"),
                     text_response("Voici les filières.")]
    r = post(client, "Quels frais à TA ?")
    assert r.status_code == 200 and r.json()["reply"] == "Voici les filières."
    search_result = ai.calls[1]["messages"][-1]["content"][0]
    assert search_result["is_error"] is True and "document search unavailable" in search_result["content"]


def test_default_embedder_dependency_does_not_load_the_model():
    from app.retrieval.embed import LazyEmbedder
    assert isinstance(chat_api.get_embedder_dep(), LazyEmbedder)

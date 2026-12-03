"""Real-model evaluation run. Skipped unless RUN_EVAL=1.

    EVAL_DATABASE_URL=postgresql+psycopg://...  EVAL_ANTHROPIC_API_KEY=...  RUN_EVAL=1 \
        python -m pytest tests/test_eval.py -v

conftest points DATABASE_URL at the test DB and blanks the API key, so the eval takes its own
EVAL_DATABASE_URL (read-only use: approved data already imported) and EVAL_ANTHROPIC_API_KEY.
Writes eval/report.md.
"""
import os

import pytest
from fastapi.testclient import TestClient

from eval.judge import ItemResult, judge, load_questions, write_report

pytestmark = [pytest.mark.eval,
              pytest.mark.skipif(os.environ.get("RUN_EVAL") != "1", reason="set RUN_EVAL=1 to run the evaluation")]


@pytest.fixture(scope="module")
def results():
    from app.agent.gateway import Gateway
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session

    from app.agent.brain import Brain
    from app.api import chat as chat_api
    from app.catalog import repository as repo
    from app.main import app
    from app.orientation.engine import StudentProfile, evaluate
    from app.orientation.rank import parse_rank
    from app.retrieval.embed import get_embedder

    items = load_questions()
    if not items:
        pytest.fail("no approved questions yet: fill backend/eval/questions.yaml from approved data")
    db_url, key = os.environ.get("EVAL_DATABASE_URL"), os.environ.get("EVAL_ANTHROPIC_API_KEY")
    if not db_url or not key:
        pytest.fail("set EVAL_DATABASE_URL and EVAL_ANTHROPIC_API_KEY for the evaluation run")

    gateway = Gateway.for_key(key)  # an OpenRouter key (sk-or-...) goes through OpenRouter
    client = gateway.client(key, max_retries=2, timeout=60.0)
    brain, embedder, engine = Brain(client, gateway=gateway), get_embedder(), create_engine(db_url)
    out: list[ItemResult] = []
    with Session(engine) as db:
        app.dependency_overrides[chat_api.get_brain] = lambda: brain
        app.dependency_overrides[chat_api.get_db] = lambda: db
        app.dependency_overrides[chat_api.get_embedder_dep] = lambda: embedder
        try:
            http = TestClient(app)
            for n, item in enumerate(items):
                sid, outside = f"eval-session-{n:04d}", []
                if item.kind == "orientation":
                    p = item.profile
                    r = http.post("/api/orientation", json={
                        "session_id": sid, "bac_series": p["bac_series"], "rank": p["rank"],
                        "interests": p.get("interests", ""), "lang": item.lang})
                    assert r.status_code == 200, f"{item.id}: orientation {r.status_code} {r.text}"
                    profile = StudentProfile(p["bac_series"].strip(), parse_rank(p["rank"]))
                    allowed = {x.program_code for x in evaluate(profile, repo.load_rules(db))}
                    outside = [x["code"] for x in r.json()["results"] if x["code"] not in allowed]
                r = http.post("/api/chat", json={"session_id": sid, "message": item.question, "lang": item.lang})
                assert r.status_code == 200, f"{item.id}: chat {r.status_code} {r.text}"
                body = r.json()
                verdict = judge(item.question, item.expected_answer, body["reply"], client, gateway)
                out.append(ItemResult(item, body["reply"], [s["url"] for s in body["sources"]], verdict, outside))
        finally:
            app.dependency_overrides.clear()
    write_report(out)
    return out


def test_accuracy_at_least_85_percent(results):
    from eval.judge import compute_metrics
    m = compute_metrics(results)
    assert m.answerable > 0, "no answerable questions in the set"
    assert m.accuracy >= 0.85, f"{m.correct}/{m.answerable} correct (see eval/report.md)"


def test_answered_items_cite_expected_source(results):
    from eval.judge import compute_metrics
    assert compute_metrics(results).answered_without_source == []


def test_unanswerable_items_are_refused(results):
    from eval.judge import compute_metrics
    m = compute_metrics(results)
    assert m.unanswerable > 0, "no unanswerable questions in the set"
    assert m.unanswerable_not_refused == []


def test_no_orientation_result_outside_engine(results):
    from eval.judge import compute_metrics
    assert compute_metrics(results).orientation_violations == []

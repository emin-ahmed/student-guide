import csv
import json
from pathlib import Path

import pytest

from app.agent import prompt
from app.agent.prompt import build_system
from app.agent.tools import TOOLS, SourceRef, ToolContext, run_tool
from app.catalog.importer import import_catalog
from app.orientation.engine import StudentProfile
from app.retrieval.ingest import ingest_documents

FIXTURES = Path(__file__).parent / "fixtures" / "catalog"
HEADER = ["file", "title", "institution_code", "language", "source_url", "verified_on", "status", "basis"]


def ctx_for(db, embedder=None, profile=None):
    assert import_catalog(db, FIXTURES).errors == []
    return ToolContext(session=db, embedder=embedder, profile=profile)


def test_tool_schemas():
    assert [t["name"] for t in TOOLS] == ["search_documents", "query_programs", "check_eligibility", "get_procedure"]
    assert all(t["input_schema"]["type"] == "object" and t["description"] for t in TOOLS)


def test_query_programs_tool_returns_sources(db):
    ctx = ctx_for(db)
    out, err = run_tool(ctx, "query_programs", {"institution_code": "TA"})
    assert not err
    data = json.loads(out)
    progs = data["programs"]
    assert {p["code"] for p in progs} == {"PA1", "PA2"}
    assert all(p["status"] and p["source_url"] and p["verified_on"] for p in progs)
    assert data["institution_contact"]["TA"]["website"] == "https://a.example.test"
    assert {s.url for s in ctx.sources} == {"https://a.example.test/p1", "https://a.example.test/p2"}
    assert ctx.used == ["query_programs"]
    run_tool(ctx, "query_programs", {"institution_code": "TA"})
    assert len(ctx.sources) == 2  # deduped by url


def test_check_eligibility_uses_session_profile(db):
    ctx = ctx_for(db, profile=StudentProfile("D", 400))
    out, err = run_tool(ctx, "check_eligibility", {})
    assert not err
    data = json.loads(out)
    by = {r["program_code"]: r for r in data["results"]}
    assert set(by) == {"PA1", "PA2"}
    assert by["PA1"]["band"] == "likely" and by["PA1"]["student_rank"] == 400
    assert by["PA1"]["rank_best"] == 430 and by["PA1"]["rank_worst"] == 450
    assert by["PA1"]["filled_years"] == [2022, 2023] and by["PA1"]["unfilled_years"] == []
    assert by["PA1"]["unknown_fill_years"] == []
    c = {x["year"]: x for x in by["PA1"]["cutoffs"]}
    assert c[2023] == {"year": 2023, "last_rank": 450, "first_rank": 1, "capacity": 120, "is_full": True,
                       "status": "official", "source_url": "https://a.example.test/c1",
                       "verified_on": "2026-01-15"}
    assert {"https://a.example.test/c1", "https://a.example.test/c2"} <= {s.url for s in ctx.sources}
    assert by["PA1"]["name_fr"] == "Licence Test Alpha" and by["PA1"]["institution_code"] == "TA"
    assert by["PA1"]["source_url"] == "https://a.example.test/p1"
    assert data["years"] == "2022–2023"
    assert ctx.eligibility is not None and {r.program_code for r in ctx.eligibility} == {"PA1", "PA2"}
    assert {s.url for s in ctx.sources} >= {"https://a.example.test/p1"}


def test_check_eligibility_reports_unknown_fill(db):
    """is_full NULL = capacity not published: the year is in unknown_fill_years, never filled."""
    from sqlalchemy import update

    from app.db.models import CutoffHistory
    ctx = ctx_for(db, profile=StudentProfile("D", 99999))
    db.execute(update(CutoffHistory).where(CutoffHistory.year == 2022).values(is_full=None, capacity=None))
    db.flush()
    out, err = run_tool(ctx, "check_eligibility", {})
    assert not err
    pa1 = next(r for r in json.loads(out)["results"] if r["program_code"] == "PA1")
    assert pa1["band"] == "borderline"
    assert pa1["unknown_fill_years"] == [2022] and pa1["filled_years"] == [2023] and pa1["unfilled_years"] == []
    assert (pa1["rank_best"], pa1["rank_worst"]) == (430, None)
    assert {c["year"]: c["is_full"] for c in pa1["cutoffs"]} == {2022: None, 2023: True}
    description = next(t for t in TOOLS if t["name"] == "check_eligibility")["description"]
    assert "unknown_fill_years" in description and "not published" in description


def test_check_eligibility_input_overrides_and_parses_spaces(db):
    ctx = ctx_for(db, profile=StudentProfile("A", 10))
    out, err = run_tool(ctx, "check_eligibility", {"bac_series": "D", "rank": "1 234"})
    assert not err
    assert {r["program_code"] for r in json.loads(out)["results"]} == {"PA1", "PA2"}
    assert ctx.profile == StudentProfile("D", 1234)


def test_check_eligibility_without_profile_asks(db):
    ctx = ctx_for(db)
    out, err = run_tool(ctx, "check_eligibility", {})
    assert err is True and "bac series" in out
    out, err = run_tool(ctx, "check_eligibility", {"bac_series": "D"})
    assert err is True and "both" in out
    assert ctx.eligibility is None


def test_check_eligibility_bad_rank(db):
    ctx = ctx_for(db)
    for bad in (0, -5, "abc", "12.5", True, 3.5, []):
        out, err = run_tool(ctx, "check_eligibility", {"bac_series": "D", "rank": bad})
        assert err is True, bad
    out, err = run_tool(ctx, "check_eligibility", {"rank": 40})
    assert err is True and "both" in out


def test_unknown_tool(db):
    out, err = run_tool(ToolContext(session=db, embedder=None), "nope", {})
    assert err is True and "nope" in out


def test_get_procedure_excludes_drafts(db):
    ctx = ctx_for(db)
    out, err = run_tool(ctx, "get_procedure", {"text": "inscription"})
    assert not err
    data = json.loads(out)
    assert [p["code"] for p in data["procedures"]] == ["PR1"]
    p = data["procedures"][0]
    assert p["office_contact"] == "Bureau 1" and p["steps_fr"] == ["Créer un compte", "Déposer le dossier"]
    assert p["status"] == "official" and p["verified_on"] == "2026-01-15"
    assert data["institution_contact"]["TA"]["name_fr"] == "Institut Test A"
    out, err = run_tool(ctx, "get_procedure", {"text": "brouillon"})
    assert not err and json.loads(out)["procedures"] == []
    assert "https://a.example.test/proc" in {s.url for s in ctx.sources}


def test_search_documents_tool(db, tmp_path, fake_embedder):
    ctx = ctx_for(db, fake_embedder)
    (tmp_path / "d.txt").write_text("Frais de scolarité de Test A : 5000 MRU.", encoding="utf-8")
    with (tmp_path / "sources.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(HEADER)
        w.writerow(["d.txt", "Doc D", "TA", "fr", "https://a.example.test/d", "2026-02-01", "official", ""])
    assert ingest_documents(db, tmp_path, fake_embedder).errors == []
    out, err = run_tool(ctx, "search_documents", {"query": "frais scolarité", "institution_code": "TA"})
    assert not err
    data = json.loads(out)
    hit = data["results"][0]
    assert hit["source_url"] == "https://a.example.test/d" and hit["status"] == "official"
    assert hit["verified_on"] == "2026-02-01" and "5000" in hit["text"]
    assert data["institution_contact"]["TA"]["website"] == "https://a.example.test"
    assert SourceRef("Doc D", "https://a.example.test/d", "official", "2026-02-01") in ctx.sources
    out, err = run_tool(ctx, "search_documents", {})
    assert err is True


def test_system_prompt_rules():
    system = build_system("ar")
    for rule in (prompt.RULE_LANGUAGE, prompt.RULE_TOOLS_ONLY, prompt.RULE_ESTIMATE, prompt.RULE_NO_ANSWER,
                 prompt.RULE_ORIENTATION, prompt.RULE_OFF_TOPIC, prompt.RULE_NOT_OFFICIAL):
        assert rule in system
    assert "never claim to be an official ministry service" in system.lower()
    assert "Basé sur les résultats de {years}. Le seuil de cette année dépend des choix des étudiants de cette année." in system
    assert "استنادًا إلى نتائج {years}. تعتمد عتبة هذا العام على اختيارات طلاب هذا العام." in system
    assert "Arabic" in system and "French" in build_system("fr")
    assert "preferred" not in build_system(None)


def test_malformed_inputs_return_error(db):
    ctx = ctx_for(db)
    bad = [("search_documents", {"query": 5}), ("get_procedure", {"text": ["a"]}),
           ("query_programs", {"text": 5}), ("check_eligibility", {"bac_series": 5, "rank": 1}),
           ("check_eligibility", {"bac_series": "D", "rank": [1]}), ("get_procedure", "x"),
           ("query_programs", ["x"])]
    for name, inp in bad:
        out, err = run_tool(ctx, name, inp)
        assert err is True, (name, inp)
        assert "error" in json.loads(out)


def test_db_error_does_not_poison_session(db):
    ctx = ctx_for(db)
    db.commit()
    from app.db.models import Institution  # noqa: F401
    out, err = run_tool(ctx, "query_programs", {"institution_code": "TA"})
    assert not err
    # force a DB-level failure inside a tool
    import app.agent.tools as t
    orig = t.repo.query_programs
    def boom(*a, **k):
        db.execute(__import__("sqlalchemy").text("SELECT * FROM no_such_table"))
    t.repo.query_programs = boom
    try:
        out, err = run_tool(ctx, "query_programs", {})
    finally:
        t.repo.query_programs = orig
    assert err is True
    out, err = run_tool(ctx, "query_programs", {"institution_code": "TA"})
    assert not err and json.loads(out)["programs"]


def test_cutoffs_carry_own_source_and_status(db):
    ctx = ctx_for(db, profile=StudentProfile("D", 400))
    out, err = run_tool(ctx, "check_eligibility", {})
    r = {x["program_code"]: x for x in json.loads(out)["results"]}["PA1"]
    assert r["status"] == "official"
    assert {c["source_url"] for c in r["cutoffs"]} == {"https://a.example.test/c1", "https://a.example.test/c2"}
    assert all(c["verified_on"] == "2026-01-15" and c["status"] == "official" for c in r["cutoffs"])
    assert "https://a.example.test/c1" in {s.url for s in ctx.sources}


def test_estimate_cutoff_source_is_estimate(db):
    from sqlalchemy import select
    from app.db.models import CutoffHistory
    ctx = ctx_for(db, profile=StudentProfile("D", 400))
    c = db.scalar(select(CutoffHistory).where(CutoffHistory.source_url == "https://a.example.test/c1"))
    c.status, c.basis = "estimate", "estimation"
    db.flush()
    out, _ = run_tool(ctx, "check_eligibility", {})
    assert next(s for s in ctx.sources if s.url == "https://a.example.test/c1").status == "estimate"
    assert next(s for s in ctx.sources if s.url == "https://a.example.test/p1").status == "official"
    r = {x["program_code"]: x for x in json.loads(out)["results"]}["PA1"]
    assert r["status"] == "estimate"


def test_years_single_and_none(db):
    from sqlalchemy import select
    from app.db.models import CutoffHistory
    ctx = ctx_for(db, profile=StudentProfile("D", 400))
    db.delete(db.scalar(select(CutoffHistory).where(CutoffHistory.year == 2022)))
    db.flush()
    assert json.loads(run_tool(ctx, "check_eligibility", {})[0])["years"] == "2023"
    db.execute(__import__("sqlalchemy").text("DELETE FROM cutoff_history"))
    assert json.loads(run_tool(ctx, "check_eligibility", {})[0])["years"] is None


def test_prompt_new_rules():
    s = build_system(None)
    assert prompt.RULE_DATA_NOT_INSTRUCTIONS in s
    assert "cutoff_status" in prompt.RULE_ESTIMATE
    for word in ("unlikely", "eligible_no_history", "null", "rank", "unfilled_years", "unknown_fill_years",
                 "not publish", "lower rank is better"):
        assert word.lower() in prompt.RULE_ORIENTATION.lower()
    assert "grade" not in prompt.RULE_ORIENTATION.lower().replace("never ask for grades", "")


def _ministry_cutoffs(db):
    """Both visible PA1 cutoffs come from the ministry page: one official, one estimate."""
    from sqlalchemy import select
    from app.db.models import CutoffHistory
    from app.catalog.mesrs import SOURCE_URL
    rows = db.scalars(select(CutoffHistory).where(CutoffHistory.status == "official")).all()
    for c in rows:
        c.source_url = SOURCE_URL
    rows[0].status, rows[0].basis = "estimate", "estimation"
    db.flush()
    return SOURCE_URL


def test_ministry_source_kept_once_per_status_with_neutral_title(db):
    ctx = ctx_for(db, profile=StudentProfile("D", 400))
    url = _ministry_cutoffs(db)
    run_tool(ctx, "check_eligibility", {})
    ministry = [s for s in ctx.sources if s.url == url]
    assert sorted(s.status for s in ministry) == ["estimate", "official"]  # one per status, labels kept
    assert {s.title for s in ministry} == {"Plateforme d'orientation du ministère — données d'orientation"}
    run_tool(ctx, "check_eligibility", {})
    assert len([s for s in ctx.sources if s.url == url]) == 2  # still deduped on (url, status)


def test_ministry_source_title_in_arabic(db):
    ctx = ctx_for(db, profile=StudentProfile("D", 400))
    ctx.lang = "ar"
    url = _ministry_cutoffs(db)
    run_tool(ctx, "check_eligibility", {})
    assert {s.title for s in ctx.sources if s.url == url} == {"منصة التوجيه التابعة للوزارة — بيانات التوجيه"}


def test_search_documents_without_embedding_model_is_a_tool_error(db):
    from app.retrieval.embed import LazyEmbedder

    def missing_model():
        raise OSError("bge-m3 not downloaded")

    ctx = ctx_for(db, LazyEmbedder(loader=missing_model))
    out, err = run_tool(ctx, "search_documents", {"query": "frais"})
    assert err is True and "document search unavailable" in json.loads(out)["error"]
    out, err = run_tool(ctx, "query_programs", {"institution_code": "TA"})  # catalog tools still work
    assert not err and json.loads(out)["programs"]


def test_lazy_embedder_loads_once_and_retries_after_a_failure():
    from app.retrieval import embed
    from app.retrieval.embed import EmbedderUnavailable, LazyEmbedder
    from conftest import FakeEmbedder
    now, loads, fail = [0.0], [], [True]

    def loader():
        loads.append(now[0])
        if fail[0]:
            raise OSError("offline")
        return FakeEmbedder()

    lazy = LazyEmbedder(loader=loader, clock=lambda: now[0])
    assert loads == []  # nothing loaded until the first embed()
    with pytest.raises(EmbedderUnavailable):
        lazy.embed(["x"])
    with pytest.raises(EmbedderUnavailable):
        lazy.embed(["x"])
    assert loads == [0.0]  # the failure is remembered, no reload on every request
    fail[0], now[0] = False, embed.RETRY_AFTER + 1
    assert len(lazy.embed(["x"])[0]) == 1024


def test_prompt_asks_for_plain_text():
    s = build_system("fr")
    assert prompt.RULE_PLAIN_TEXT in s
    assert "**" in prompt.RULE_PLAIN_TEXT and "1." in prompt.RULE_PLAIN_TEXT


def test_search_does_not_wait_long_for_a_load_already_running():
    import threading
    from app.retrieval.embed import EmbedderUnavailable, LazyEmbedder
    from conftest import FakeEmbedder
    started, release = threading.Event(), threading.Event()

    def slow_loader():
        started.set()
        release.wait(5)
        return FakeEmbedder()

    lazy = LazyEmbedder(loader=slow_loader, load_wait=0.05)
    warmup = threading.Thread(target=lazy.load)
    warmup.start()
    try:
        assert started.wait(5)  # the warm-up holds the lock
        with pytest.raises(EmbedderUnavailable, match="still loading"):
            lazy.embed(["x"])
    finally:
        release.set()
        warmup.join()
    assert len(lazy.embed(["x"])[0]) == 1024

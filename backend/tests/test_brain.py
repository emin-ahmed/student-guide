import anthropic
import httpx
import pytest

from app.agent.brain import AIUnavailable, Brain
from app.agent.tools import ToolContext
from app.sessions import SessionStore
from conftest import FakeAnthropic, text_response, tool_response
from test_tools import ctx_for


def test_brain_runs_tool_then_answers(db):
    ai = FakeAnthropic([tool_response("query_programs", {"institution_code": "TA"}),
                        text_response("Voici les filières.")])
    ctx = ctx_for(db)
    reply = Brain(ai).respond(ctx, [], "Quelles filières à TA ?")
    assert reply.text == "Voici les filières."
    assert reply.sources and all(s.status for s in reply.sources)
    assert reply.tools_used == ["query_programs"]
    # the tool result went back to the model
    last = ai.calls[1]["messages"][-1]
    assert last["role"] == "user" and last["content"][0]["type"] == "tool_result"


def test_brain_stops_after_max_steps(db):
    ai = FakeAnthropic([tool_response("query_programs", {"institution_code": "TA"}, f"t{i}") for i in range(7)])
    reply = Brain(ai).respond(ctx_for(db), [], "x")
    assert reply.text == ""
    assert len(ai.calls) == 6


def test_brain_api_error_raises_unavailable(db):
    err = anthropic.APIConnectionError(request=httpx.Request("POST", "https://x"))
    with pytest.raises(AIUnavailable):
        Brain(FakeAnthropic([err])).respond(ctx_for(db), [], "x")


def test_session_expiry():
    now = [100.0]
    store = SessionStore(ttl_seconds=0, clock=lambda: now[0])
    first = store.get("abcdefgh")
    first.history.append({"role": "user", "content": "hi"})
    now[0] += 1
    assert store.get("abcdefgh") is not first
    assert store.get("abcdefgh").history == []


def test_session_kept_within_ttl_and_clear():
    now = [0.0]
    store = SessionStore(ttl_seconds=10, clock=lambda: now[0])
    s = store.get("abcdefgh")
    now[0] = 5
    assert store.get("abcdefgh") is s
    store.clear("abcdefgh")
    assert store.get("abcdefgh") is not s


def test_rank_programs_filters_and_appends():
    from app.agent.brain import Brain
    from app.orientation.engine import Band, EligibilityResult
    from conftest import FakeAnthropic, text_response
    res = [EligibilityResult(c, Band.likely, 15, (2023,), (2023,), (), 12, 12, "official") for c in ("A", "B", "C")]
    ai = FakeAnthropic([text_response('```json\n{"order": ["X", "C", "C", "A"], "reasons": {"A": " bien ", "X": "no"}}\n```')])
    ranking = Brain(ai).rank_programs(res, {}, "maths", "fr")
    assert ranking.order == ["C", "A", "B"]
    assert ranking.reasons == {"A": "bien"}

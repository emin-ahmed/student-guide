"""Agent loop against the real AI API contract (claude-api skill, claude-sonnet-5-5, ruling R21).

Most tests use the scripted FakeAnthropic. The tests marked "real SDK" run the installed
anthropic SDK against an in-process HTTP transport (no network), so they check what the SDK
actually puts on the wire: the thinking blocks sent back, the beta header and the parameters.
"""
import json

import anthropic
import httpx2
import pytest

from app.agent import brain as brain_mod
from app.agent.brain import CHAT_DEADLINE, EFFORT, FALLBACK_BETA, AIUnavailable, Brain
from app.config import settings
from app.orientation.engine import Band, EligibilityResult
from conftest import (FakeAnthropic, refusal_response, response, text_block, text_response, thinking_block,
                      tool_response, tool_use_block)
from test_tools import ctx_for


def status_error(cls, code):
    req = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
    return cls("boom", response=httpx2.Response(code, request=req), body=None)


# ------------------------------------------------------------------ C1: blocks sent back unchanged
def test_thinking_block_before_tool_use_is_sent_back_unchanged(db):
    think, use = thinking_block(signature="sig-A"), tool_use_block("query_programs", {"institution_code": "TA"})
    first = response("tool_use", think, use)
    ai = FakeAnthropic([first, text_response("Voici.")])
    reply = Brain(ai).respond(ctx_for(db), [], "Quelles filières à TA ?")
    assert reply.text == "Voici."
    assistant, results = ai.calls[1]["messages"][-2:]
    assert assistant["role"] == "assistant"
    assert assistant["content"] is first.content  # the response content itself, not a rebuilt copy
    assert assistant["content"][0] is think and think.signature == "sig-A" and think.thinking == ""
    assert results["role"] == "user" and [r["tool_use_id"] for r in results["content"]] == ["toolu_1"]


def test_text_between_tool_calls_and_unknown_blocks_are_kept(db):
    other = text_block("Je regarde le catalogue.")
    fallback = type("Block", (), {"type": "fallback"})()  # a block type the loop does not know
    first = response("tool_use", fallback, thinking_block(), other,
                     tool_use_block("query_programs", {"institution_code": "TA"}))
    ai = FakeAnthropic([first, text_response("ok")])
    Brain(ai).respond(ctx_for(db), [], "x")
    assert [b.type for b in ai.calls[1]["messages"][-2]["content"]] == ["fallback", "thinking", "text", "tool_use"]


def test_multiple_tool_uses_answered_in_one_user_message(db):
    first = response("tool_use", thinking_block(),
                     tool_use_block("query_programs", {"institution_code": "TA"}, "toolu_a"),
                     tool_use_block("get_procedure", {"text": "inscription"}, "toolu_b"))
    ai = FakeAnthropic([first, text_response("fini")])
    reply = Brain(ai).respond(ctx_for(db), [], "x")
    assert reply.text == "fini" and reply.tools_used == ["query_programs", "get_procedure"]
    sent = ai.calls[1]["messages"]
    assert [m["role"] for m in sent] == ["user", "assistant", "user"]
    results = sent[-1]["content"]
    assert [(r["type"], r["tool_use_id"]) for r in results] == [("tool_result", "toolu_a"),
                                                                 ("tool_result", "toolu_b")]


def test_final_text_read_by_type_after_thinking(db):
    ai = FakeAnthropic([response("end_turn", thinking_block(), text_block("Réponse."))])
    assert Brain(ai).respond(ctx_for(db), [], "x").text == "Réponse."


# ------------------------------------------------------------------ errors and refusals
@pytest.mark.parametrize("cls,code", [(anthropic.InternalServerError, 500), (anthropic.BadRequestError, 400),
                                      (anthropic.RateLimitError, 429)])
def test_api_status_error_maps_to_unavailable(db, cls, code):
    with pytest.raises(AIUnavailable):
        Brain(FakeAnthropic([status_error(cls, code)])).respond(ctx_for(db), [], "x")


def test_status_error_after_a_tool_round_maps_to_unavailable(db):
    ai = FakeAnthropic([tool_response("query_programs", {}), status_error(anthropic.InternalServerError, 529)])
    with pytest.raises(AIUnavailable):
        Brain(ai).respond(ctx_for(db), [], "x")


def test_refusal_gives_empty_reply_and_no_partial_text(db):
    declined = response("refusal", text_block("partial"), stop_details=None)  # mid-output decline
    for resp in (refusal_response("cyber"), declined):
        reply = Brain(FakeAnthropic([resp])).respond(ctx_for(db), [], "x")
        assert reply.text == "" and reply.sources == []


def test_refusal_after_tool_round_drops_sources(db):
    ai = FakeAnthropic([tool_response("query_programs", {"institution_code": "TA"}), refusal_response()])
    reply = Brain(ai).respond(ctx_for(db), [], "x")
    assert reply.text == "" and reply.sources == []


# ------------------------------------------------------------------ I1: request parameters and budgets
def test_chat_request_parameters(db):
    ai = FakeAnthropic([text_response("ok")])
    Brain(ai).respond(ctx_for(db), [], "x")
    call = ai.calls[0]
    assert call["model"] == settings.ai_model == "claude-sonnet-5-5"
    assert call["max_tokens"] == settings.ai_max_tokens >= 8000
    assert call["output_config"] == {"effort": "low"} and EFFORT == "low"
    assert call["betas"] == [FALLBACK_BETA] == ["server-side-fallback-2026-07-01"]
    assert call["fallbacks"] == "default"
    assert "thinking" not in call  # adaptive thinking, the model default
    assert "tool_choice" not in call  # default "auto"; forced tool use is a 400 on Sonnet 5.5


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


def test_chat_deadline_raises_unavailable(db):
    clock = Clock()

    def slow_tool_round(_kwargs):
        clock.now += CHAT_DEADLINE + 1
        return tool_response("query_programs", {"institution_code": "TA"})

    ai = FakeAnthropic([slow_tool_round, text_response("too late")])
    with pytest.raises(AIUnavailable):
        Brain(ai, clock=clock).respond(ctx_for(db), [], "x")
    assert len(ai.calls) == 1  # no request is started after the deadline


def test_per_request_timeout_fits_in_time_left(db):
    clock = Clock()

    def round_taking(seconds):
        def call(_kwargs):
            clock.now += seconds
            return tool_response("query_programs", {"institution_code": "TA"}, f"t{seconds}")
        return call

    ai = FakeAnthropic([round_taking(25), round_taking(20), text_response("ok")])
    assert Brain(ai, clock=clock).respond(ctx_for(db), [], "x").text == "ok"
    assert ai.options == [{"timeout": 30.0, "max_retries": 1},   # 60 s left
                          {"timeout": 30.0, "max_retries": 0},   # 35 s left
                          {"timeout": 15.0, "max_retries": 0}]   # 15 s left


def _results():
    return [EligibilityResult(c, Band.likely, 15, (2023,), (2023,), (), 12, 12, "official") for c in ("A", "B")]


def test_rank_request_parameters():
    ai = FakeAnthropic([text_response('{"order": ["B", "A"], "reasons": {}}')])
    assert Brain(ai).rank_programs(_results(), {}, "", "fr").order == ["B", "A"]
    call = ai.calls[0]
    assert call["output_config"] == {"effort": "low"} and call["max_tokens"] == settings.ai_max_tokens
    assert call["betas"] == [FALLBACK_BETA] and call["fallbacks"] == "default"
    assert ai.options == [{"timeout": brain_mod.RANK_TIMEOUT, "max_retries": 0}] and brain_mod.RANK_TIMEOUT == 8.0


def test_rank_refusal_is_unavailable():
    with pytest.raises(AIUnavailable):
        Brain(FakeAnthropic([refusal_response()])).rank_programs(_results(), {}, "", "fr")


def test_rank_reads_text_after_thinking():
    ai = FakeAnthropic([response("end_turn", thinking_block(), text_block('{"order": ["B"]}'))])
    assert Brain(ai).rank_programs(_results(), {}, "", "fr").order == ["B", "A"]


# ------------------------------------------------------------------ real SDK on an in-process transport
def api_message(stop_reason, content, stop_details=None):
    return {"id": "msg_1", "type": "message", "role": "assistant", "model": "claude-sonnet-5-5",
            "content": content, "stop_reason": stop_reason, "stop_sequence": None,
            "stop_details": stop_details, "usage": {"input_tokens": 10, "output_tokens": 5}}


def real_client(replies):
    """anthropic.Anthropic whose HTTP layer returns `replies` in order and records each request."""
    sent = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        sent.append({"headers": dict(request.headers), "body": json.loads(request.content)})
        status, body = replies.pop(0)
        return httpx2.Response(status, json=body)

    client = anthropic.Anthropic(api_key="test", http_client=anthropic.DefaultHttpxClient(
        transport=httpx2.MockTransport(handler)))
    return client, sent


def test_real_sdk_sends_thinking_blocks_back_unchanged(db):
    thinking = {"type": "thinking", "thinking": "", "signature": "EqQBCkYIBxgCKkA-opaque"}
    tools = [{"type": "tool_use", "id": "toolu_a", "name": "query_programs", "input": {"institution_code": "TA"}},
             {"type": "tool_use", "id": "toolu_b", "name": "get_procedure", "input": {"text": "inscription"}}]
    client, sent = real_client([
        (200, api_message("tool_use", [thinking, *tools])),
        (200, api_message("end_turn", [{"type": "thinking", "thinking": "", "signature": "s2"},
                                       {"type": "text", "text": "Voici la réponse."}])),
    ])
    reply = Brain(client).respond(ctx_for(db), [], "Quelles filières à TA ?")
    assert reply.text == "Voici la réponse."
    first, second = sent
    for req in sent:
        assert FALLBACK_BETA in req["headers"]["anthropic-beta"]
        assert req["body"]["fallbacks"] == "default"
        assert req["body"]["output_config"] == {"effort": "low"}
        assert req["body"]["max_tokens"] == settings.ai_max_tokens
        assert "thinking" not in req["body"] and "tool_choice" not in req["body"]
    msgs = second["body"]["messages"]
    assert [m["role"] for m in msgs] == ["user", "assistant", "user"]
    assert msgs[1]["content"][0] == thinking  # byte-for-byte what the API returned
    assert [b["type"] for b in msgs[1]["content"]] == ["thinking", "tool_use", "tool_use"]
    assert [b["id"] for b in msgs[1]["content"][1:]] == ["toolu_a", "toolu_b"]
    assert [(r["type"], r["tool_use_id"]) for r in msgs[2]["content"]] == [("tool_result", "toolu_a"),
                                                                          ("tool_result", "toolu_b")]


def test_real_sdk_refusal_and_status_error(db):
    client, _ = real_client([(200, api_message("refusal", [], {"type": "refusal", "category": "cyber",
                                                                "explanation": None}))])
    assert Brain(client).respond(ctx_for(db), [], "x").text == ""
    client, sent = real_client([(400, {"type": "error", "error": {"type": "invalid_request_error",
                                                                  "message": "bad"}})])
    with pytest.raises(AIUnavailable):
        Brain(client).respond(ctx_for(db), [], "x")
    assert len(sent) == 1  # a 400 is not retried

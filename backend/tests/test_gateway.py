"""The AI gateway: Anthropic directly, or OpenRouter's Anthropic-compatible API for an OpenRouter key."""
import json

import anthropic
import httpx2
import pytest

from app.agent.brain import FALLBACK_BETA, Brain
from app.agent.gateway import OPENROUTER_BASE_URL, Gateway
from eval.judge import judge
from conftest import FakeAnthropic, text_response
from test_brain_api import api_message
from test_tools import ctx_for


def test_key_prefix_picks_the_gateway():
    assert Gateway.for_key("sk-or-v1-abc").openrouter
    assert Gateway.for_key("  sk-or-v1-abc\n").openrouter
    assert not Gateway.for_key("sk-ant-api03-abc").openrouter
    assert not Gateway.for_key("").openrouter


@pytest.mark.parametrize("name, expected", [
    ("claude-sonnet-5-5", "anthropic/claude-sonnet-5.5"),
    ("claude-haiku-5-5", "anthropic/claude-haiku-5.5"),
    ("claude-sonnet-5", "anthropic/claude-sonnet-5"),
    ("anthropic/claude-opus-5.5", "anthropic/claude-opus-5.5"),  # already an OpenRouter id: kept
])
def test_openrouter_model_names(name, expected):
    assert Gateway(openrouter=True).model(name) == expected
    assert Gateway(openrouter=False).model(name) == name


def _recording_client(gateway, key, sent, body):
    def handler(request: httpx2.Request) -> httpx2.Response:
        sent.append({"url": str(request.url), "headers": dict(request.headers),
                     "body": json.loads(request.content)})
        return httpx2.Response(200, json=body)
    return gateway.client(key, http_client=anthropic.DefaultHttpxClient(transport=httpx2.MockTransport(handler)))


def test_openrouter_client_sends_bearer_only(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-must-not-leak")
    sent = []
    client = _recording_client(Gateway(openrouter=True), "sk-or-v1-test", sent,
                               api_message("end_turn", [{"type": "text", "text": "ok"}]))
    client.messages.create(model="m", max_tokens=10, messages=[{"role": "user", "content": "hi"}])
    (req,) = sent
    assert req["url"] == f"{OPENROUTER_BASE_URL}/v1/messages"
    assert req["headers"]["authorization"] == "Bearer sk-or-v1-test"
    assert "x-api-key" not in req["headers"]


def test_brain_through_openrouter_pins_anthropic_and_skips_the_fallback_beta(db):
    sent = []
    gw = Gateway(openrouter=True)
    client = _recording_client(gw, "sk-or-v1-test", sent,
                               api_message("end_turn", [{"type": "text", "text": "Bonjour."}]))
    reply = Brain(client, gateway=gw).respond(ctx_for(db), [], "Salut")
    assert reply.text == "Bonjour."
    (req,) = sent
    body = req["body"]
    assert body["model"] == "anthropic/claude-sonnet-5.5"
    assert body["provider"] == {"order": ["anthropic"], "allow_fallbacks": False}
    assert body["output_config"] == {"effort": "low"}
    assert "fallbacks" not in body  # OpenRouter has its own `fallbacks` field: never send ours
    assert FALLBACK_BETA not in req["headers"].get("anthropic-beta", "")


def test_brain_direct_keeps_the_fallback_beta():
    ai = FakeAnthropic([text_response('{"order": [], "reasons": {}}')])
    Brain(ai, gateway=Gateway(openrouter=False)).rank_programs([], {}, "", "fr")
    (call,) = ai.calls
    assert call["betas"] == [FALLBACK_BETA] and call["fallbacks"] == "default"
    assert call["model"] == "claude-sonnet-5-5"
    assert "extra_body" not in call


def test_judge_through_openrouter():
    ai = FakeAnthropic([text_response('{"correct": true, "refused": false, "note": "ok"}')])
    judge("q", "a", "r", ai, gateway=Gateway(openrouter=True))
    (call,) = ai.calls
    assert call["model"] == "anthropic/claude-haiku-5.5"
    assert call["extra_body"] == {"provider": {"order": ["anthropic"], "allow_fallbacks": False}}

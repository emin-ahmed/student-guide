"""The agent brain: calls the AI model, runs the tools it chooses, returns the reply.

Model requests follow the claude-api skill for claude-sonnet-5-5 (ruling R21):
- adaptive thinking (the model default) at effort "low", with max_tokens sized for thinking
  plus the reply (settings.ai_max_tokens);
- tool_choice left at its default, "auto" (forced tool use is a 400 on this model);
- the assistant's response.content is sent back unchanged: thinking blocks (also the text the
  model writes between tool calls) must be passed back as they came, never rebuilt or dropped;
- server-side refusal fallback (beta server-side-fallback-2026-07-01, fallbacks="default") when
  calling Anthropic directly, and stop_reason is checked for "refusal" before any content is read.
An OpenRouter key routes the same requests through OpenRouter (see app/agent/gateway.py).
"""
import json
import logging
import time
from dataclasses import dataclass, field

import anthropic

from app.agent.gateway import Gateway
from app.agent.prompt import build_system
from app.agent.tools import TOOLS, SourceRef, ToolContext, run_tool
from app.catalog.repository import ProgramView
from app.config import settings
from app.orientation.engine import EligibilityResult

log = logging.getLogger(__name__)
CHAT_DEADLINE = 60.0  # wall clock for one student turn, every tool round included
CALL_TIMEOUT = 30.0  # per model request
CALL_RETRIES = 2  # SDK retries per request, reduced when the deadline leaves no room
RANK_TIMEOUT = 8.0  # ranking is optional: fail fast, no retries
MAX_STEPS = 6  # tool rounds per student turn
EFFORT = "low"  # chat and ranking are routine routes (ruling R21)
FALLBACK_BETA = "server-side-fallback-2026-07-01"


class AIUnavailable(Exception):
    """The AI service could not be reached, answered with an error, or ran out of time."""


@dataclass
class AgentReply:
    text: str
    sources: list[SourceRef] = field(default_factory=list)
    tools_used: list[str] = field(default_factory=list)


@dataclass
class Ranking:
    order: list[str]
    reasons: dict[str, str]


_LANG_NAMES = {"ar": "Arabic", "fr": "French"}


def _first_json_object(text: str) -> dict | None:
    start = text.find("{")
    while start != -1:
        try:
            obj, _ = json.JSONDecoder().raw_decode(text, start)
        except ValueError:
            start = text.find("{", start + 1)
            continue
        if isinstance(obj, dict):
            return obj
        start = text.find("{", start + 1)
    return None


def _text_of(response) -> str:
    """The reply text: text blocks only, read by type (a response can start with thinking blocks)."""
    return "".join(b.text for b in response.content if b.type == "text").strip()


def _create(client, gateway: Gateway, **kwargs):
    """One model request at low effort; server-side refusal fallback when calling Anthropic directly."""
    if gateway.openrouter:
        return client.messages.create(output_config={"effort": EFFORT}, **gateway.extras(), **kwargs)
    return client.beta.messages.create(
        betas=[FALLBACK_BETA], fallbacks="default", output_config={"effort": EFFORT}, **kwargs)


def _log_refusal(response, route: str) -> None:
    details = getattr(response, "stop_details", None)
    log.warning("AI declined the %s request (category=%s)", route, getattr(details, "category", None))


class Brain:
    def __init__(self, client=None, clock=time.monotonic, gateway: Gateway | None = None):
        self.gateway = gateway or Gateway.for_key(settings.anthropic_api_key)
        self.client = client or self.gateway.client(settings.anthropic_api_key,
                                                    max_retries=CALL_RETRIES, timeout=CALL_TIMEOUT)
        self.clock = clock

    def _client_within(self, deadline: float):
        """The client, with a timeout and retry count that fit in the time left before deadline."""
        remaining = deadline - self.clock()
        if remaining <= 0:
            raise AIUnavailable("chat deadline exceeded")
        timeout = min(CALL_TIMEOUT, remaining)
        retries = max(0, min(CALL_RETRIES, int(remaining // timeout) - 1))
        return self.client.with_options(timeout=timeout, max_retries=retries)

    def respond(self, ctx: ToolContext, history: list[dict], user_message: str,
                lang: str | None = None) -> AgentReply:
        """Run one student turn. Raises AIUnavailable on API errors and after CHAT_DEADLINE seconds.
        An empty reply text means the turn produced no usable answer (refusal, too many steps)."""
        system = build_system(lang)
        messages = [*history, {"role": "user", "content": user_message}]
        deadline = self.clock() + CHAT_DEADLINE
        try:
            for _ in range(MAX_STEPS):
                response = _create(self._client_within(deadline), self.gateway,
                                   model=self.gateway.model(settings.ai_model),
                                   max_tokens=settings.ai_max_tokens, system=system, tools=TOOLS,
                                   messages=messages)
                if response.stop_reason == "refusal":  # check before reading any content
                    _log_refusal(response, "chat")
                    return AgentReply(text="", sources=[], tools_used=ctx.used)
                if response.stop_reason != "tool_use":
                    if response.stop_reason == "max_tokens":
                        log.warning("Chat reply hit max_tokens (%s)", settings.ai_max_tokens)
                    return AgentReply(text=_text_of(response), sources=ctx.sources, tools_used=ctx.used)

                # Append the turn unchanged (thinking, text, tool_use and fallback blocks alike).
                messages.append({"role": "assistant", "content": response.content})
                results = []
                for block in response.content:
                    if block.type == "tool_use":
                        result, is_error = run_tool(ctx, block.name, block.input)
                        results.append({"type": "tool_result", "tool_use_id": block.id,
                                        "content": result, "is_error": is_error})
                messages.append({"role": "user", "content": results})  # every result in one message
        except anthropic.APIError as exc:  # connection, timeout and status errors
            log.warning("AI service unavailable: %s", exc)
            raise AIUnavailable(str(exc)) from exc

        log.warning("Agent used too many tool steps")
        return AgentReply(text="", sources=ctx.sources, tools_used=ctx.used)

    def rank_programs(self, results: list[EligibilityResult], programs: dict[str, ProgramView],
                      interests: str, lang: str) -> Ranking:
        """Ask the model to order the engine's programs by fit with the student's interests.

        The caller must still filter the answer: the model may only reorder and explain.
        """
        items = []
        for r in results:
            p = programs.get(r.program_code)
            items.append({
                "code": r.program_code,
                "name_fr": p.name_fr if p else None, "name_ar": p.name_ar if p else None,
                "institution": p.institution_name_fr if p else None,
                "band": r.band.value, "student_rank": r.rank,
                "rank_best": r.rank_best, "rank_worst": r.rank_worst,
                "filled_years": list(r.filled_years), "unfilled_years": list(r.unfilled_years),
                "unknown_fill_years": list(r.unknown_fill_years),
                "cutoff_status": r.cutoff_status})
        system = (
            "You help a Mauritanian bac holder compare university programs they are already eligible for. "
            "A lower rank is better. The list was decided by a rules engine; you may only reorder it and explain. Never add, "
            "remove or invent programs, and never state facts (fees, deadlines, cutoffs) beyond the data given. "
            f"Write the reasons in {_LANG_NAMES.get(lang, 'French')}. Reply with one JSON object only: "
            '{"order": [program codes, best fit first], "reasons": {code: one or two sentences}}.')
        user = json.dumps({"student_interests": interests or "(none given)", "programs": items},
                          ensure_ascii=False)
        try:
            response = _create(self.client.with_options(timeout=RANK_TIMEOUT, max_retries=0), self.gateway,
                               model=self.gateway.model(settings.ai_model), max_tokens=settings.ai_max_tokens, system=system,
                               messages=[{"role": "user", "content": user}])
        except anthropic.APIError as exc:
            log.warning("AI service unavailable for ranking: %s", exc)
            raise AIUnavailable(str(exc)) from exc
        if response.stop_reason == "refusal":  # check before reading any content
            _log_refusal(response, "ranking")
            raise AIUnavailable("ranking declined")
        text = _text_of(response)
        data = _first_json_object(text)
        if data is None or not isinstance(data.get("order"), list):
            log.warning("Ranking reply was not usable JSON: %.200r", text)
            raise AIUnavailable("unparsable ranking reply")
        known = {r.program_code for r in results}
        order: list[str] = []
        for code in data["order"]:
            if isinstance(code, str) and code in known and code not in order:
                order.append(code)
        order += [r.program_code for r in results if r.program_code not in order]
        raw = data.get("reasons") if isinstance(data.get("reasons"), dict) else {}
        reasons = {c: t.strip() for c, t in raw.items() if c in known and isinstance(t, str) and t.strip()}
        return Ranking(order=order, reasons=reasons)

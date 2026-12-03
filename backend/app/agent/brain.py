"""The agent brain: calls the AI model, runs the tools it chooses, returns the reply."""
import json
import logging
from dataclasses import dataclass, field

import anthropic

from app.agent.prompt import build_system
from app.agent.tools import TOOLS, SourceRef, ToolContext, run_tool
from app.catalog.repository import ProgramView
from app.config import settings
from app.orientation.engine import EligibilityResult

log = logging.getLogger(__name__)
RANK_TIMEOUT = 8.0  # ranking is optional: fail fast, no retries
MAX_STEPS = 6  # tool rounds per student turn


class AIUnavailable(Exception):
    """The AI service could not be reached or answered with an error."""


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


def _block_to_dict(block) -> dict:
    """Turn a response block back into the format the API accepts as input."""
    if block.type == "text":
        return {"type": "text", "text": block.text}
    if block.type == "tool_use":
        return {"type": "tool_use", "id": block.id, "name": block.name, "input": block.input}
    return {"type": "text", "text": ""}


class Brain:
    def __init__(self, client=None):
        self.client = client or anthropic.Anthropic(api_key=settings.anthropic_api_key,
                                                    max_retries=2, timeout=30.0)

    def respond(self, ctx: ToolContext, history: list[dict], user_message: str,
                lang: str | None = None) -> AgentReply:
        system = build_system(lang)
        messages = [*history, {"role": "user", "content": user_message}]
        try:
            for _ in range(MAX_STEPS):
                response = self.client.messages.create(
                    model=settings.ai_model, max_tokens=settings.ai_max_tokens,
                    system=system, tools=TOOLS, messages=messages)
                if response.stop_reason != "tool_use":
                    text = "".join(b.text for b in response.content if b.type == "text").strip()
                    return AgentReply(text=text, sources=ctx.sources, tools_used=ctx.used)

                messages.append({"role": "assistant", "content": [_block_to_dict(b) for b in response.content]})
                results = []
                for block in response.content:
                    if block.type == "tool_use":
                        result, is_error = run_tool(ctx, block.name, block.input)
                        results.append({"type": "tool_result", "tool_use_id": block.id,
                                        "content": result, "is_error": is_error})
                messages.append({"role": "user", "content": results})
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
            response = self.client.with_options(timeout=RANK_TIMEOUT, max_retries=0).messages.create(
                model=settings.ai_model, max_tokens=settings.ai_max_tokens, system=system,
                messages=[{"role": "user", "content": user}])
        except anthropic.APIError as exc:
            log.warning("AI service unavailable for ranking: %s", exc)
            raise AIUnavailable(str(exc)) from exc
        text = "".join(b.text for b in response.content if b.type == "text")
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

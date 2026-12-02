"""The agent brain: calls the AI model, runs the tools it chooses, returns the reply."""
import logging
from dataclasses import dataclass, field

import anthropic

from app.agent.prompt import build_system
from app.agent.tools import TOOLS, SourceRef, ToolContext, run_tool
from app.config import settings

log = logging.getLogger(__name__)
MAX_STEPS = 6  # tool rounds per student turn


class AIUnavailable(Exception):
    """The AI service could not be reached or answered with an error."""


@dataclass
class AgentReply:
    text: str
    sources: list[SourceRef] = field(default_factory=list)
    tools_used: list[str] = field(default_factory=list)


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

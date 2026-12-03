"""Which service carries the AI requests: Anthropic directly, or OpenRouter's Anthropic-compatible API.

An OpenRouter key (prefix "sk-or-") in ANTHROPIC_API_KEY switches to OpenRouter. There:
- the key goes as a Bearer token to https://openrouter.ai/api (the SDK adds /v1/messages);
- model names take OpenRouter's form: claude-sonnet-5-5 becomes anthropic/claude-sonnet-5.5;
- requests are pinned to Anthropic as provider, without falling back to another provider, so the
  thinking blocks passed back between turns come from, and go to, the same service;
- the Anthropic server-side fallback beta is not sent: OpenRouter's own `fallbacks` field means
  something else. A refusal still ends the turn through the stop_reason check.
"""
import re
from dataclasses import dataclass

import anthropic

OPENROUTER_BASE_URL = "https://openrouter.ai/api"
OPENROUTER_KEY_PREFIX = "sk-or-"
OPENROUTER_PROVIDER = {"order": ["anthropic"], "allow_fallbacks": False}
_VERSIONED = re.compile(r"(claude-[a-z]+)-(\d+)-(\d+)")


@dataclass(frozen=True)
class Gateway:
    openrouter: bool = False

    @classmethod
    def for_key(cls, key: str) -> "Gateway":
        return cls(openrouter=key.strip().startswith(OPENROUTER_KEY_PREFIX))

    def client(self, key: str, **options) -> anthropic.Anthropic:
        if self.openrouter:
            return anthropic.Anthropic(api_key=None, auth_token=key.strip(), base_url=OPENROUTER_BASE_URL,
                                       **options)
        return anthropic.Anthropic(api_key=key.strip(), **options)

    def model(self, name: str) -> str:
        if not self.openrouter or "/" in name:
            return name
        m = _VERSIONED.fullmatch(name)
        return f"anthropic/{m[1]}-{m[2]}.{m[3]}" if m else f"anthropic/{name}"

    def extras(self) -> dict:
        """Extra request arguments for this gateway (OpenRouter: the provider pin)."""
        return {"extra_body": {"provider": OPENROUTER_PROVIDER}} if self.openrouter else {}

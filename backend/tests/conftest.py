"""Test setup: env vars first, then imports. Needs the docker db (guide_test)."""
import hashlib
import math
import os

os.environ.setdefault("TEST_DATABASE_URL", "postgresql+psycopg://guide:guide@localhost:5434/guide_test")
os.environ["DATABASE_URL"] = os.environ["TEST_DATABASE_URL"]
os.environ.update({"ADMIN_API_KEY": "admin-test-key", "ANTHROPIC_API_KEY": "test"})

import pytest  # noqa: E402
from sqlalchemy import text  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.db.models import apply_schema, engine  # noqa: E402
from app.retrieval.text import normalize  # noqa: E402


@pytest.fixture
def db():
    """A Session on the test database, schema dropped and re-applied per test."""
    with engine.begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE"))
        conn.execute(text("CREATE SCHEMA public"))
    apply_schema(engine)
    with Session(engine) as session:
        yield session
        session.rollback()


class FakeEmbedder:
    """Deterministic 1024-dim vectors from token hashes; no model download."""
    dim = 1024

    def embed(self, texts: list[str]) -> list[list[float]]:
        out = []
        for t in texts:
            vec = [0.0] * self.dim
            for tok in normalize(t).split():
                h = int.from_bytes(hashlib.sha256(tok.encode()).digest()[:8], "big")
                vec[h % self.dim] += 1.0 if (h >> 63) == 0 else -1.0
            norm = math.sqrt(sum(v * v for v in vec)) or 1.0
            out.append([v / norm for v in vec])
        return out


@pytest.fixture
def fake_embedder():
    return FakeEmbedder()


# ------------------------------------------------------------------ fake AI
from types import SimpleNamespace  # noqa: E402


def _usage():
    return SimpleNamespace(input_tokens=100, output_tokens=20)


def text_block(text):
    return SimpleNamespace(type="text", text=text)


def thinking_block(thinking="", signature="sig-1"):
    """A thinking block as Sonnet 5.5 returns it (text omitted by default, signature kept)."""
    return SimpleNamespace(type="thinking", thinking=thinking, signature=signature)


def tool_use_block(name, tool_input, id="toolu_1"):
    return SimpleNamespace(type="tool_use", id=id, name=name, input=tool_input)


def response(stop_reason, *blocks, stop_details=None):
    return SimpleNamespace(stop_reason=stop_reason, content=list(blocks), stop_details=stop_details,
                           usage=_usage())


def text_response(text):
    return response("end_turn", text_block(text))


def tool_response(name, tool_input, id="toolu_1"):
    return response("tool_use", tool_use_block(name, tool_input, id))


def refusal_response(category="general_harms"):
    """A policy decline: HTTP 200, stop_reason "refusal", content empty (declined before output)."""
    return response("refusal", stop_details=SimpleNamespace(type="refusal", category=category, explanation=None))


class FakeAnthropic:
    """Scripted stand-in for anthropic.Anthropic: pops responses from a queue, records calls.
    An Exception in the queue is raised instead of returned; a callable is called with the
    request kwargs and its result used (e.g. to advance a fake clock).
    client.messages and client.beta.messages are the same recorder."""

    def __init__(self, responses=()):
        self.responses = list(responses)
        self.calls = []
        self.options = []
        self.messages = self
        self.beta = SimpleNamespace(messages=self)

    def with_options(self, **kwargs):
        self.options.append(kwargs)
        return self

    def create(self, **kwargs):
        # snapshot: the brain keeps appending to the same list
        self.calls.append({**kwargs, "messages": [dict(m) for m in kwargs["messages"]]})
        item = self.responses.pop(0)
        if callable(item):
            item = item(kwargs)
        if isinstance(item, Exception):
            raise item
        return item


@pytest.fixture
def fake_ai():
    return FakeAnthropic()

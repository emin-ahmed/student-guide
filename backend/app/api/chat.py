import logging
from dataclasses import asdict
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.agent.brain import AIUnavailable, Brain
from app.agent.tools import ToolContext
from app.db.models import SessionLocal
from app.retrieval.embed import lazy_embedder
from app.sessions import sessions

log = logging.getLogger(__name__)
router = APIRouter()

MAX_HISTORY_MESSAGES = 20  # text turns kept per session (10 exchanges)

UNAVAILABLE = {
    "fr": "Le service est momentanément indisponible. Réessayez dans quelques instants.",
    "ar": "الخدمة غير متاحة مؤقتًا. حاول مرة أخرى بعد قليل.",
}
FALLBACK = {
    "fr": "Je n'ai pas pu répondre à cette question. Pouvez-vous la reformuler ?",
    "ar": "لم أتمكن من الإجابة على هذا السؤال. هل يمكنك إعادة صياغته؟",
}


class ChatIn(BaseModel):
    session_id: str = Field(min_length=8, max_length=64)
    message: str = Field(min_length=1, max_length=2000)
    lang: Literal["ar", "fr"] | None = None


class SourceOut(BaseModel):
    title: str
    url: str
    status: str
    verified_on: str | None = None


class ChatOut(BaseModel):
    reply: str
    sources: list[SourceOut]


def get_brain() -> Brain:
    return Brain()


def get_db():
    with SessionLocal() as session:
        yield session


def get_embedder_dep():
    # The model loads on the first document search, not here: a missing model must not
    # break questions the catalog tools can answer.
    return lazy_embedder


@router.post("/chat", response_model=ChatOut)
def chat(body: ChatIn, brain: Brain = Depends(get_brain), db: Session = Depends(get_db),
         embedder=Depends(get_embedder_dep)) -> ChatOut:
    lang = body.lang or "fr"
    state = sessions.get(body.session_id)
    ctx = ToolContext(session=db, embedder=embedder, profile=state.profile, lang=lang)
    try:
        reply = brain.respond(ctx, list(state.history), body.message, lang=body.lang)
    except AIUnavailable:
        raise HTTPException(status_code=503, detail=UNAVAILABLE[lang]) from None
    state.profile = ctx.profile
    if not reply.text:
        return ChatOut(reply=FALLBACK[lang], sources=[])
    state.history.extend([{"role": "user", "content": body.message},
                          {"role": "assistant", "content": reply.text}])
    del state.history[:-MAX_HISTORY_MESSAGES]
    return ChatOut(reply=reply.text, sources=[SourceOut(**asdict(s)) for s in reply.sources])

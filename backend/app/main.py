import logging
import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import admin, chat, orientation
from app.config import settings
from app.retrieval.embed import EmbedderUnavailable, lazy_embedder

log = logging.getLogger(__name__)


def _warm_embedder() -> None:
    try:
        lazy_embedder.load()
        log.info("embedding model loaded")
    except EmbedderUnavailable:
        log.warning("embedding model not loaded at startup; document search is unavailable for now")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    if settings.embedder_warmup:  # load bge-m3 in the background so the first search is fast
        threading.Thread(target=_warm_embedder, name="embedder-warmup", daemon=True).start()
    yield


app = FastAPI(title="student-guide", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()],
    allow_methods=["*"],
    allow_headers=["*"],
)


app.include_router(chat.router, prefix="/api")
app.include_router(orientation.router, prefix="/api")
app.include_router(admin.router, prefix="/api/admin")


@app.get("/api/health")
def health():
    return {"ok": True}

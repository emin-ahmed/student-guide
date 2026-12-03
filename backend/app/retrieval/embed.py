"""Embedding models. Tests use a fake; production uses BAAI/bge-m3."""
import logging
import threading
import time
from functools import lru_cache
from typing import Callable, Protocol

log = logging.getLogger(__name__)

RETRY_AFTER = 300.0  # seconds before a failed model load is tried again
LOAD_WAIT = 20.0  # seconds a search waits for a load already running (e.g. the startup warm-up)


class Embedder(Protocol):
    dim: int

    def embed(self, texts: list[str]) -> list[list[float]]: ...


class EmbedderUnavailable(RuntimeError):
    """The embedding model could not be loaded (missing download, offline, out of memory...)."""


class BgeM3Embedder:
    dim = 1024

    def __init__(self, model_name: str = "BAAI/bge-m3"):
        from sentence_transformers import SentenceTransformer  # heavy import, load lazily
        self._model = SentenceTransformer(model_name)

    def embed(self, texts: list[str]) -> list[list[float]]:
        return self._model.encode(texts, normalize_embeddings=True).tolist()


@lru_cache(maxsize=1)
def get_embedder() -> Embedder:
    return BgeM3Embedder()


class LazyEmbedder:
    """Loads the real model on the first embed() call, not when a request starts.

    A load failure raises EmbedderUnavailable (the search tool turns it into a tool error, so
    questions answered from the catalog still work) and is remembered for RETRY_AFTER seconds,
    so a missing model does not slow every request down.
    """
    dim = 1024

    def __init__(self, loader: Callable[[], Embedder] = get_embedder, clock=time.monotonic,
                 load_wait: float = LOAD_WAIT):
        self._loader, self._clock, self._load_wait = loader, clock, load_wait
        self._lock = threading.Lock()
        self._failed_at: float | None = None

    def load(self) -> Embedder:
        # A load already running in another thread (a slow download) must not hold a chat turn
        # past its deadline: wait a little, then report search as unavailable for this turn.
        if not self._lock.acquire(timeout=self._load_wait):
            raise EmbedderUnavailable("embedding model still loading")
        try:
            if self._failed_at is not None and self._clock() - self._failed_at < RETRY_AFTER:
                raise EmbedderUnavailable("embedding model unavailable (recent load failure)")
            try:
                model = self._loader()
            except Exception as exc:
                self._failed_at = self._clock()
                log.exception("embedding model failed to load")
                raise EmbedderUnavailable(f"embedding model unavailable: {type(exc).__name__}") from exc
            self._failed_at = None
            return model
        finally:
            self._lock.release()

    def embed(self, texts: list[str]) -> list[list[float]]:
        return self.load().embed(texts)


lazy_embedder = LazyEmbedder()

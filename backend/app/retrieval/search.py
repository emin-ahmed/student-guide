"""Hybrid search over ingested chunks: vector cosine + Postgres full-text, fused with RRF."""
import re
from dataclasses import dataclass
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.catalog.repository import VISIBLE_STATUSES
from app.db.models import Chunk, Document, Institution
from app.retrieval.embed import Embedder
from app.retrieval.text import normalize

CANDIDATES = 20  # per ranking
RRF_K = 60

_FR_STOPWORDS = """le la les de des du un une et en au aux pour par comment quel quelle quels quelles est sont
ce ces que qui quoi dans sur avec je tu il elle on nous vous mon ma mes son sa ses qu ou où"""
_AR_STOPWORDS = """في من على الى إلى عن ما ماذا هي هو هل كيف متى اين أين او أو و ان أن إن التي الذي هذا هذه
ذلك تلك مع"""
STOPWORDS = frozenset(normalize(w) for w in (_FR_STOPWORDS + " " + _AR_STOPWORDS).split())


def query_tokens(query: str) -> list[str]:
    """Distinct content tokens of a normalized query: no stopwords, no 1-char tokens."""
    seen: dict[str, None] = {}
    for tok in re.findall(r"\w+", normalize(query)):
        if len(tok) >= 2 and tok not in STOPWORDS:
            seen.setdefault(tok)
    return list(seen)


@dataclass
class ChunkHit:
    text: str
    document_title: str
    institution_code: str | None
    source_url: str
    verified_on: date | None
    status: str
    score: float


def _base(institution_code: str | None):
    """Chunks of visible documents (and visible institution, if any)."""
    stmt = (select(Chunk.id)
            .join(Document, Chunk.document_id == Document.id)
            .join(Institution, Document.institution_id == Institution.id, isouter=True)
            .where(Document.status.in_(VISIBLE_STATUSES))
            .where(Document.institution_id.is_(None) | Institution.status.in_(VISIBLE_STATUSES)))
    if institution_code:
        stmt = stmt.where(Institution.code == institution_code)
    return stmt


def search(session: Session, query: str, embedder: Embedder, k: int = 6,
           institution_code: str | None = None) -> list[ChunkHit]:
    norm = normalize(query)
    if not norm.strip():
        return []

    vector = embedder.embed([query])[0]
    vec_ids = session.scalars(
        _base(institution_code).order_by(Chunk.embedding.cosine_distance(vector), Chunk.id)
        .limit(CANDIDATES)).all()

    scores: dict[int, float] = {}
    tokens = query_tokens(query)
    fts_ids = []
    if tokens:
        tsvector = func.to_tsvector("simple", Chunk.content_norm)  # matches the GIN index expression
        tsquery = func.plainto_tsquery("simple", tokens[0])
        for tok in tokens[1:]:
            tsquery = tsquery.op("||")(func.plainto_tsquery("simple", tok))
        fts_ids = session.scalars(
            _base(institution_code).where(tsvector.op("@@")(tsquery))
            .order_by(func.ts_rank(tsvector, tsquery).desc(), Chunk.id)
            .limit(CANDIDATES)).all()

    for ranking in (vec_ids, fts_ids):
        for rank, chunk_id in enumerate(ranking, start=1):
            scores[chunk_id] = scores.get(chunk_id, 0.0) + 1.0 / (RRF_K + rank)
    top = sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))[:k]
    if not top:
        return []

    rows = session.execute(
        select(Chunk.id, Chunk.content, Document, Institution.code)
        .join(Document, Chunk.document_id == Document.id)
        .join(Institution, Document.institution_id == Institution.id, isouter=True)
        .where(Chunk.id.in_([cid for cid, _ in top]))).all()
    by_id = {r[0]: r for r in rows}
    return [ChunkHit(text=by_id[cid][1], document_title=by_id[cid][2].title or by_id[cid][2].file,
                     institution_code=by_id[cid][3], source_url=by_id[cid][2].source_url or "",
                     verified_on=by_id[cid][2].verified_on, status=by_id[cid][2].status, score=score)
            for cid, score in top]

from __future__ import annotations

from ..models.schemas import Chunk


class BM25Retriever:
    """
    BM25Okapi keyword retriever.

    Provides sparse signal that complements dense vector search:
    good at exact-match terms that embeddings may dilute.
    """

    def __init__(self, chunks: list[Chunk]):
        from rank_bm25 import BM25Okapi

        self._chunks = chunks
        tokenized = [c.text.lower().split() for c in chunks]
        self._bm25 = BM25Okapi(tokenized) if chunks else None

    def search(self, query: str, top_k: int = 10) -> list[tuple[str, float]]:
        """Return [(chunk_id, normalised_score), ...] sorted by score descending."""
        if not self._bm25 or not self._chunks:
            return []

        scores = self._bm25.get_scores(query.lower().split())
        max_score = float(max(scores)) if max(scores) > 0 else 1.0

        top_indices = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)[:top_k]

        return [
            (self._chunks[i].chunk_id, round(float(scores[i]) / max_score, 6))
            for i in top_indices
            if scores[i] > 0.0
        ]

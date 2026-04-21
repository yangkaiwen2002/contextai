from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ..models.schemas import Chunk
from ..pipeline.embedder import Embedder, get_embedder
from .bm25_retriever import BM25Retriever
from .vector_store import VectorStore


@dataclass
class SearchResult:
    """
    One retrieval result with all three individual scores preserved.
    Used by the agent and inspector panels to show pre-rerank breakdown.
    """
    chunk: Chunk
    vector_score: float     # FAISS cosine similarity (0–1 on normalised vectors)
    bm25_score: float       # BM25 score normalised to 0–1 against this query's max
    rrf_score: float        # Reciprocal Rank Fusion combined score


def _reciprocal_rank_fusion(
    rankings: list[list[tuple[str, float]]],
    k: int = 60,
) -> list[tuple[str, float]]:
    """
    Combine multiple ranked lists via Reciprocal Rank Fusion.

    RRF score = Σ  1 / (k + rank_i)

    k=60 is the standard constant from the original RRF paper
    (Cormack et al., 2009). It dampens the impact of very high
    individual ranks without discarding late-appearing results.
    """
    scores: dict[str, float] = {}
    for ranking in rankings:
        for rank, (doc_id, _) in enumerate(ranking):
            scores[doc_id] = scores.get(doc_id, 0.0) + 1.0 / (k + rank + 1)
    return sorted(scores.items(), key=lambda x: x[1], reverse=True)


class HybridRetriever:
    """
    Dense + sparse retrieval fused with Reciprocal Rank Fusion.

    Dense  (FAISS / cosine)  → captures semantic similarity
    Sparse (BM25Okapi)       → captures exact keyword matches
    RRF                      → robust combination without score normalisation
    """

    def __init__(self, chunks: list[Chunk], embedder: Embedder | None = None):
        self._chunk_map: dict[str, Chunk] = {c.chunk_id: c for c in chunks}
        self._vector_store = VectorStore(chunks)
        self._bm25 = BM25Retriever(chunks)
        self._embedder = embedder or get_embedder()

    def search(
        self,
        query: str,
        top_k: int = 5,
        candidate_k: int | None = None,
    ) -> list[tuple[Chunk, float]]:
        """
        Return up to top_k (chunk, rrf_score) pairs, best first.

        candidate_k controls how many candidates each sub-retriever
        considers before fusion; defaults to 3× top_k.
        """
        fetch_k = candidate_k or top_k * 3

        query_emb = self._embedder.embed_query(query)
        dense = self._vector_store.search(query_emb, top_k=fetch_k)
        sparse = self._bm25.search(query, top_k=fetch_k)

        fused = _reciprocal_rank_fusion([dense, sparse])[:top_k]

        return [
            (self._chunk_map[cid], score)
            for cid, score in fused
            if cid in self._chunk_map
        ]

    def search_detailed(
        self,
        query: str,
        top_k: int = 5,
        candidate_k: int | None = None,
    ) -> list[SearchResult]:
        """
        Same as search() but returns SearchResult objects that expose the
        individual vector, BM25, and RRF scores for inspector display.
        """
        fetch_k = candidate_k or top_k * 3

        query_emb = self._embedder.embed_query(query)
        dense = self._vector_store.search(query_emb, top_k=fetch_k)
        sparse = self._bm25.search(query, top_k=fetch_k)

        vector_map = dict(dense)
        bm25_map   = dict(sparse)

        fused = _reciprocal_rank_fusion([dense, sparse])[:top_k]

        return [
            SearchResult(
                chunk=self._chunk_map[cid],
                vector_score=round(vector_map.get(cid, 0.0), 5),
                bm25_score=round(bm25_map.get(cid, 0.0), 5),
                rrf_score=round(score, 5),
            )
            for cid, score in fused
            if cid in self._chunk_map
        ]

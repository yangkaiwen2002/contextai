from __future__ import annotations

import numpy as np

from ..models.schemas import Chunk


class VectorStore:
    """
    In-memory FAISS index over chunk embeddings.

    Uses IndexFlatIP (inner product) on L2-normalised vectors, which is
    equivalent to cosine similarity. Rebuilt from stored embeddings on
    every instantiation — suitable for this scale; a persistent index
    would be the next step for larger corpora.
    """

    def __init__(self, chunks: list[Chunk]):
        import faiss

        self._id_to_chunk: dict[str, Chunk] = {c.chunk_id: c for c in chunks}

        valid = [c for c in chunks if c.embedding]
        if not valid:
            self._index = None
            self._ids: list[str] = []
            return

        dim = len(valid[0].embedding)
        embeddings = np.array([c.embedding for c in valid], dtype=np.float32)

        self._index = faiss.IndexFlatIP(dim)
        self._index.add(embeddings)
        self._ids = [c.chunk_id for c in valid]

    def search(self, query_embedding: np.ndarray, top_k: int = 10) -> list[tuple[str, float]]:
        """Return [(chunk_id, cosine_score), ...] sorted by score descending."""
        if self._index is None or self._index.ntotal == 0:
            return []

        k = min(top_k, self._index.ntotal)
        query = query_embedding.reshape(1, -1).astype(np.float32)
        scores, indices = self._index.search(query, k)

        return [
            (self._ids[idx], float(score))
            for idx, score in zip(indices[0], scores[0])
            if idx >= 0 and score > 0.0
        ]

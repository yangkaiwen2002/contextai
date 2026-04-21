from __future__ import annotations

import numpy as np
from functools import cached_property


class Embedder:
    """
    Lazy-loading sentence embedding model.

    Uses all-MiniLM-L6-v2 (22 MB, 384-dim). Downloaded once to
    ~/.cache/huggingface/ on first use; subsequent calls are instant.
    """

    MODEL_NAME = "all-MiniLM-L6-v2"

    @cached_property
    def _model(self):
        from sentence_transformers import SentenceTransformer
        return SentenceTransformer(self.MODEL_NAME)

    def embed(self, texts: list[str]) -> np.ndarray:
        """Return L2-normalised embeddings for a batch of texts. Shape: (N, 384)."""
        return self._model.encode(
            texts,
            normalize_embeddings=True,
            show_progress_bar=False,
            batch_size=64,
        )

    def embed_query(self, text: str) -> np.ndarray:
        """Return a single L2-normalised query embedding. Shape: (384,)."""
        return self._model.encode(
            [text],
            normalize_embeddings=True,
            show_progress_bar=False,
        )[0]

    @property
    def dimension(self) -> int:
        return self._model.get_sentence_embedding_dimension()


# Module-level singleton so the model is loaded at most once per process.
_embedder: Embedder | None = None


def get_embedder() -> Embedder:
    global _embedder
    if _embedder is None:
        _embedder = Embedder()
    return _embedder

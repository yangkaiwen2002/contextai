from typing import List, Tuple

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from ..models.schemas import Chunk


class Retriever:
    def __init__(self, chunks: List[Chunk]):
        self.chunks = chunks
        self._vectorizer: TfidfVectorizer | None = None
        self._matrix = None

        if chunks:
            self._vectorizer = TfidfVectorizer(
                ngram_range=(1, 2),
                max_df=0.95,
                min_df=1,
                sublinear_tf=True,
            )
            self._matrix = self._vectorizer.fit_transform(
                [c.text for c in chunks]
            )

    def retrieve(self, question: str, top_k: int = 5) -> List[Tuple[Chunk, float]]:
        """Return top-k (chunk, score) pairs ranked by TF-IDF cosine similarity."""
        if not self.chunks or self._vectorizer is None:
            return []

        question_vec = self._vectorizer.transform([question])
        scores: np.ndarray = cosine_similarity(question_vec, self._matrix).flatten()

        # Keep only chunks with non-zero similarity.
        nonzero = np.where(scores > 0)[0]
        if len(nonzero) == 0:
            # Fall back: return top_k by score even if all are 0.
            indices = np.argsort(scores)[-top_k:][::-1]
        else:
            k = min(top_k, len(nonzero))
            indices = nonzero[np.argsort(scores[nonzero])[-k:][::-1]]

        return [(self.chunks[i], float(scores[i])) for i in indices]

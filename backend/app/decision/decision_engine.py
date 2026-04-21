from __future__ import annotations

import re

import numpy as np

from ..models.schemas import Chunk, Source

# Thresholds for labelling confidence buckets.
HIGH_CONFIDENCE = 0.72
MEDIUM_CONFIDENCE = 0.45
MIN_RETRIEVAL_SCORE = 0.25  # below this a chunk is considered noise


class DecisionEngine:
    """
    Explicit scoring and sufficiency layer.

    Deliberately NOT a hidden prompt — all logic is in Python so it can be
    unit-tested, logged, and explained without calling the LLM.

    Scoring signals:
      - retrieval_score : RRF fusion score from HybridRetriever
      - term_coverage   : fraction of query keywords that appear in the chunk
      - length_factor   : mild penalty for very short (<80 chars) chunks
    """

    def score_chunks(
        self,
        chunks_with_scores: list[tuple[Chunk, float]],
        query: str,
    ) -> list[tuple[Chunk, float]]:
        """
        Re-rank chunks using multi-signal scoring and return sorted best-first.
        """
        query_terms = set(re.findall(r"\b\w{3,}\b", query.lower()))

        rescored: list[tuple[Chunk, float]] = []
        for chunk, retrieval_score in chunks_with_scores:
            text_lower = chunk.text.lower()

            term_hits = sum(1 for t in query_terms if t in text_lower)
            term_coverage = term_hits / max(len(query_terms), 1)

            length = len(chunk.text)
            length_factor = 1.0 if length >= 80 else 0.75

            final = (
                retrieval_score * 0.65
                + term_coverage  * 0.25
                + 0.10 * length_factor
            )
            rescored.append((chunk, round(final, 5)))

        return sorted(rescored, key=lambda x: x[1], reverse=True)

    def evaluate_sufficiency(
        self,
        chunks_with_scores: list[tuple[Chunk, float]],
        query: str,
        min_chunks: int = 2,
    ) -> dict:
        """
        Determine whether the retrieved context is likely sufficient.

        Returns:
            sufficient  : bool
            confidence  : float  0–1
            label       : "high" | "medium" | "low" | "none"
            top_score   : float
        """
        if not chunks_with_scores:
            return {
                "sufficient": False,
                "confidence": 0.0,
                "label": "none",
                "top_score": 0.0,
            }

        scores = [s for _, s in chunks_with_scores]
        top_score = max(scores)
        avg_top3 = float(np.mean(scores[:3]))
        n_above_min = sum(1 for s in scores if s >= MIN_RETRIEVAL_SCORE)
        coverage_ratio = min(n_above_min / min_chunks, 1.0)

        confidence = round(
            top_score   * 0.50
            + avg_top3  * 0.30
            + coverage_ratio * 0.20,
            4,
        )

        sufficient = (
            top_score >= MIN_RETRIEVAL_SCORE
            and n_above_min >= min_chunks
        )

        if confidence >= HIGH_CONFIDENCE:
            label = "high"
        elif confidence >= MEDIUM_CONFIDENCE:
            label = "medium"
        else:
            label = "low"

        return {
            "sufficient": sufficient,
            "confidence": confidence,
            "label": label,
            "top_score": top_score,
        }

    def score_chunks_detailed(
        self,
        chunks_with_scores: list[tuple[Chunk, float]],
        query: str,
    ) -> list[dict]:
        """
        Same scoring logic as score_chunks() but returns the full breakdown
        per chunk so the inspector panel can display term coverage, length
        penalty, and input RRF score separately.

        Returns a list of dicts sorted by decision_score descending:
          {chunk, rrf_score, decision_score, term_coverage, length_ok}
        """
        query_terms = set(re.findall(r"\b\w{3,}\b", query.lower()))

        results = []
        for chunk, retrieval_score in chunks_with_scores:
            text_lower = chunk.text.lower()

            term_hits = sum(1 for t in query_terms if t in text_lower)
            term_coverage = term_hits / max(len(query_terms), 1)

            length = len(chunk.text)
            length_ok = length >= 80
            length_factor = 1.0 if length_ok else 0.75

            decision_score = (
                retrieval_score * 0.65
                + term_coverage  * 0.25
                + 0.10 * length_factor
            )

            results.append({
                "chunk":          chunk,
                "rrf_score":      round(retrieval_score, 5),
                "decision_score": round(decision_score, 5),
                "term_coverage":  round(term_coverage, 4),
                "length_ok":      length_ok,
            })

        return sorted(results, key=lambda x: x["decision_score"], reverse=True)

    def build_sources(
        self,
        chunks_with_scores: list[tuple[Chunk, float]],
        preview_length: int = 280,
    ) -> list[Source]:
        return [
            Source(
                chunk_id=chunk.chunk_id,
                file=chunk.source_file,
                preview=(
                    chunk.text[:preview_length] + "…"
                    if len(chunk.text) > preview_length
                    else chunk.text
                ),
                score=round(score, 4),
            )
            for chunk, score in chunks_with_scores
        ]

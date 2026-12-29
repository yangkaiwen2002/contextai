"""Exact retrieval over caller-scoped rows. No cross-scope fallback."""

from __future__ import annotations

import numpy as np

from .bm25_retriever import bm25
from .hybrid_retriever import _reciprocal_rank_fusion
from .router import detect

__all__ = ["detect", "search"]

# A retrieval noise floor, not a calibrated probability of correctness.
MIN_COSINE = 0.42


def _cosines(embedder, query: str, rows: list[dict]) -> list[float]:
    if embedder is None:
        raise RuntimeError("向量模型未配置，请使用关键词检索。")
    vector = np.asarray(embedder.embed_query(query), dtype=np.float32)
    matrix = np.asarray(embedder.embed([r["text"] for r in rows]), dtype=np.float32)
    if matrix.ndim != 2 or matrix.shape != (len(rows), vector.size) or vector.ndim != 1:
        raise ValueError("文档向量与查询向量的维度不一致。")
    # Both sides are already L2-normalized by the embedder.
    similarities = np.einsum("ij,j->i", matrix, vector)
    if not np.isfinite(similarities).all():
        raise ValueError("向量模型返回无效数值。")
    return similarities.clip(-1, 1).tolist()


def search(
    query: str, rows: list[dict], mode: str, embedder=None, limit: int = 6
) -> list[dict]:
    """Search text + title + keywords for BM25, text only for cosine.

    Ranks are one-based
    across that pool, before limiting results. Score is an explainable heuristic
    for display/abstention, independent of which ranks determine ordering.
    """
    if mode not in {"keyword", "vector", "hybrid"}:
        raise ValueError("未知的检索模式。")
    if not query.strip() or not rows or limit <= 0:
        return []
    sparse = [(0.0, 0.0, [])] * len(rows)
    if mode != "vector":
        sparse = bm25(
            query,
            [
                " ".join(
                    [row.get("title", ""), row["text"], *(row.get("keywords") or [])]
                )
                for row in rows
            ],
        )
    cosine = _cosines(embedder, query, rows) if mode != "keyword" else [0.0] * len(rows)
    # Use row indices to avoid conflating uploaded chunks sharing a document ID.
    sparse_order = sorted(
        ((i, s[0]) for i, s in enumerate(sparse) if s[0] > 0), key=lambda item: -item[1]
    )
    dense_order = sorted(
        ((i, c) for i, c in enumerate(cosine) if c >= MIN_COSINE),
        key=lambda item: -item[1],
    )
    sparse_rank = {i: rank for rank, (i, _) in enumerate(sparse_order, 1)}
    dense_rank = {i: rank for rank, (i, _) in enumerate(dense_order, 1)}
    fused = _reciprocal_rank_fusion([sparse_order, dense_order])
    peak = sparse_order[0][1] if sparse_order else 1.0
    hits = []
    for i, rrf in fused[:limit]:
        raw, coverage, terms = sparse[i]
        lexical = 0.7 * coverage + 0.3 * raw / peak
        hits.append(
            {
                **rows[i],
                "score": round(max(cosine[i], lexical), 5),
                "bm25": round(raw, 6),
                "cosine": round(cosine[i], 6),
                "rrf": round(rrf, 8) if mode == "hybrid" else 0.0,
                "terms": terms,
                "dense_rank": dense_rank.get(i),
                "sparse_rank": sparse_rank.get(i),
            }
        )
    return hits

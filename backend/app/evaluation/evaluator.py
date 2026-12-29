from __future__ import annotations

import json
import logging
from dataclasses import asdict, dataclass
from pathlib import Path

_LOG_DIR = Path(__file__).parent.parent.parent / "data" / "logs"
logger = logging.getLogger("contextai.evaluator")


@dataclass
class QueryTrace:
    timestamp: str
    session_id: str | None
    query: str
    iterations: int
    chunks_retrieved: int
    confidence: float
    latency_ms: float
    retrieval_scores: list[float]
    answer_length: int


class Evaluator:
    """
    Records per-query traces to a JSONL file and exposes aggregate metrics.

    JSONL (one JSON object per line) lets you tail -f the file during
    development and feed it into any analytics tool later.
    """

    def __init__(self):
        _LOG_DIR.mkdir(parents=True, exist_ok=True)
        self._log_path = _LOG_DIR / "query_traces.jsonl"

    def record(self, trace: QueryTrace) -> None:
        with open(self._log_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(asdict(trace)) + "\n")

        logger.info(
            "query=%r conf=%.3f latency=%.0fms iter=%d chunks=%d",
            trace.query[:60],
            trace.confidence,
            trace.latency_ms,
            trace.iterations,
            trace.chunks_retrieved,
        )

    def summary_stats(self, last_n: int = 100) -> dict:
        """Aggregate metrics over the last N queries."""
        if not self._log_path.exists():
            return {"total_queries": 0}

        lines = self._log_path.read_text(encoding="utf-8").splitlines()
        traces = [json.loads(line) for line in lines if line.strip()]

        if not traces:
            return {"total_queries": 0}

        recent = traces[-last_n:]
        confs = [t["confidence"] for t in recent]
        lats = [t["latency_ms"] for t in recent]
        iters = [t["iterations"] for t in recent]
        lats_sorted = sorted(lats)

        return {
            "total_queries": len(traces),
            "window_n": len(recent),
            "avg_confidence": round(sum(confs) / len(confs), 3),
            "avg_latency_ms": round(sum(lats) / len(lats), 1),
            "p95_latency_ms": round(lats_sorted[int(0.95 * len(lats_sorted))], 1),
            "avg_iterations": round(sum(iters) / len(iters), 2),
            "multi_iteration_rate": round(
                sum(1 for i in iters if i > 1) / len(iters), 3
            ),
        }

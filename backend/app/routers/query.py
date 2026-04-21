from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException

from ..agent.agent import Agent
from ..decision.decision_engine import DecisionEngine
from ..evaluation.evaluator import Evaluator, QueryTrace
from ..memory.memory_store import MemoryStore
from ..models.schemas import QueryRequest, QueryResponse
from ..pipeline.embedder import get_embedder
from ..retrieval.hybrid_retriever import HybridRetriever
from ..services.llm import get_client
from ..services.store import Store

router = APIRouter()

_store = Store()
_decision = DecisionEngine()
_memory = MemoryStore()
_evaluator = Evaluator()


@router.post("/query", response_model=QueryResponse)
async def query_documents(request: QueryRequest):
    """
    Agent-powered query endpoint.

    The agent plans, retrieves via hybrid search, evaluates sufficiency,
    optionally refines, then synthesises a structured answer with full
    reasoning trace.
    """
    chunks = _store.load_chunks()
    if not chunks:
        raise HTTPException(
            status_code=400,
            detail="No documents indexed yet. Upload at least one document first.",
        )

    retriever = HybridRetriever(chunks, embedder=get_embedder())
    agent = Agent(
        retriever=retriever,
        decision=_decision,
        memory=_memory,
        client=get_client(),
    )

    result = await agent.run(
        question=request.query,
        top_k=request.top_k,
        session_id=request.session_id,
    )

    _evaluator.record(QueryTrace(
        timestamp=datetime.now(timezone.utc).isoformat(),
        session_id=request.session_id,
        query=request.query,
        iterations=result.iterations,
        chunks_retrieved=len(result.sources),
        confidence=result.confidence,
        latency_ms=result.latency_ms,
        retrieval_scores=[s.score for s in result.sources],
        answer_length=len(result.answer),
    ))

    return result

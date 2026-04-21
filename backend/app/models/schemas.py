from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


# ── Core storage model ────────────────────────────────────────────────────────

class Chunk(BaseModel):
    chunk_id: str
    source_file: str
    text: str
    start_char: int
    end_char: int
    embedding: list[float] | None = None
    metadata: dict[str, Any] = {}


# ── Upload ────────────────────────────────────────────────────────────────────

class UploadResponse(BaseModel):
    filename: str
    chunks_created: int
    message: str


# ── Query request ─────────────────────────────────────────────────────────────

class QueryRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=2000)
    top_k: int = Field(default=5, ge=1, le=20)
    session_id: str | None = None


# ── Inspector data models (all fields exposed to frontend) ────────────────────

class RetrievalCandidate(BaseModel):
    """One chunk as returned by hybrid retrieval, before decision-engine reranking."""
    chunk_id: str
    file: str
    preview: str
    vector_score: float     # FAISS cosine similarity
    bm25_score: float       # BM25Okapi normalised score
    rrf_score: float        # Reciprocal Rank Fusion score


class RankedChunk(BaseModel):
    """One chunk after decision-engine scoring, with full breakdown."""
    chunk_id: str
    file: str
    preview: str
    rrf_score: float        # input to decision engine
    decision_score: float   # final weighted score
    term_coverage: float    # 0–1: fraction of query keywords found in chunk
    length_ok: bool         # True if chunk is ≥ 80 chars


class AgentIteration(BaseModel):
    """One search+evaluate cycle inside the agent loop."""
    number: int
    query: str                              # exact query sent to retriever
    candidates: list[RetrievalCandidate]    # pre-rerank results
    evaluation: str | None = None           # "sufficient" | "insufficient"
    eval_confidence: float | None = None
    missing_aspects: str | None = None


class ConfidenceBreakdown(BaseModel):
    """Decomposed confidence so the frontend can show all three signals."""
    retrieval: float        # from DecisionEngine.evaluate_sufficiency
    retrieval_label: str    # "high" | "medium" | "low"
    llm: float              # Claude self-reported confidence
    blended: float          # 0.6 × llm + 0.4 × retrieval


# ── Source citation (in final answer) ────────────────────────────────────────

class Source(BaseModel):
    chunk_id: str
    file: str
    preview: str
    score: float


# ── Reasoning trace step ─────────────────────────────────────────────────────

class ReasoningStep(BaseModel):
    step: int
    action: str             # "search" | "evaluate" | "synthesize"
    query: str | None = None
    result_count: int | None = None
    note: str | None = None


# ── Final query response ──────────────────────────────────────────────────────

class QueryResponse(BaseModel):
    # Core answer
    answer: str
    sources: list[Source]
    confidence: float
    key_context: str
    # Timing
    latency_ms: float = 0.0
    iterations: int = 1
    # Inspector data
    agent_iterations: list[AgentIteration] = []
    reranked_chunks: list[RankedChunk] = []
    confidence_breakdown: ConfidenceBreakdown | None = None
    reasoning_trace: list[ReasoningStep] = []


# ── Health / metrics ──────────────────────────────────────────────────────────

class HealthResponse(BaseModel):
    status: str
    documents_indexed: int
    total_chunks: int


# ── Memory ────────────────────────────────────────────────────────────────────

class ConversationTurn(BaseModel):
    role: str
    content: str


class MemoryResponse(BaseModel):
    session_id: str
    history: list[ConversationTurn]
    turn_count: int

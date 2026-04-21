from __future__ import annotations

import json
import logging
import re
import time
from dataclasses import dataclass, field

from anthropic import AsyncAnthropic

from ..decision.decision_engine import DecisionEngine
from ..memory.memory_store import MemoryStore
from ..models.schemas import (
    AgentIteration,
    Chunk,
    ConfidenceBreakdown,
    QueryResponse,
    RankedChunk,
    ReasoningStep,
    RetrievalCandidate,
)
from ..retrieval.hybrid_retriever import HybridRetriever, SearchResult

logger = logging.getLogger("contextai.agent")

# ── Tool definitions ──────────────────────────────────────────────────────────

_TOOLS = [
    {
        "name": "search_knowledge_base",
        "description": (
            "Search the document knowledge base for relevant chunks. "
            "Call this first with a targeted query, then again with a refined "
            "query if the initial results are insufficient."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Focused search query. Be specific — avoid filler words.",
                },
                "top_k": {
                    "type": "integer",
                    "description": "Number of chunks to retrieve (default 5, max 10).",
                    "default": 5,
                },
            },
            "required": ["query"],
        },
    },
    {
        "name": "evaluate_sufficiency",
        "description": (
            "Assess whether the retrieved context is sufficient to answer "
            "the question. Call this after each search to decide whether to "
            "search again or proceed to your final answer."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "has_enough": {
                    "type": "boolean",
                    "description": "True if the retrieved context covers the question.",
                },
                "confidence": {
                    "type": "number",
                    "description": "Your confidence (0.0–1.0) that the context is complete.",
                },
                "missing_aspects": {
                    "type": "string",
                    "description": (
                        "If has_enough is false, describe what specific information "
                        "is still missing."
                    ),
                },
            },
            "required": ["has_enough", "confidence"],
        },
    },
]

# ── System prompt ─────────────────────────────────────────────────────────────

_SYSTEM = """\
You are a precise knowledge-retrieval agent with access to a document knowledge base via tools.

## Workflow
1. Call `search_knowledge_base` with a targeted query.
2. Call `evaluate_sufficiency` to assess the retrieved context.
3. If `has_enough` is false and you have not yet searched twice, refine your \
query and call `search_knowledge_base` again, then `evaluate_sufficiency` again.
4. Once you have sufficient context (or after two searches), output your final answer.

## Final answer format
Respond with **only** valid JSON — no markdown fences, no extra text:
{
  "answer": "<answer in markdown, grounded in retrieved context>",
  "confidence": <float 0.0–1.0>,
  "key_context": "<the single most relevant excerpt from the retrieved chunks>"
}

## Rules
- Use ONLY information from the retrieved chunks. Never hallucinate.
- If the knowledge base does not contain relevant information, say so clearly.
- Be direct and precise. Lead with the answer, then support with evidence.
"""


# ── Internal accumulator ──────────────────────────────────────────────────────

@dataclass
class _AccumEntry:
    """Full scoring detail for one chunk, accumulated across all iterations."""
    chunk: Chunk
    vector_score: float
    bm25_score: float
    rrf_score: float
    decision_score: float
    term_coverage: float
    length_ok: bool


@dataclass
class _IterBuilder:
    """Mutable builder for one AgentIteration, assembled across two tool calls."""
    number: int
    query: str
    candidates: list[RetrievalCandidate] = field(default_factory=list)
    evaluation: str | None = None
    eval_confidence: float | None = None
    missing_aspects: str | None = None

    def to_schema(self) -> AgentIteration:
        return AgentIteration(
            number=self.number,
            query=self.query,
            candidates=self.candidates,
            evaluation=self.evaluation,
            eval_confidence=self.eval_confidence,
            missing_aspects=self.missing_aspects,
        )


# ── Agent ─────────────────────────────────────────────────────────────────────

class Agent:
    """
    Claude-powered agent: plan → search → evaluate → [refine] → synthesise.

    Every intermediate step is captured and returned in the response so the
    frontend inspector can show the full reasoning trace.
    """

    MAX_ITERATIONS = 3

    def __init__(
        self,
        retriever: HybridRetriever,
        decision: DecisionEngine,
        memory: MemoryStore,
        client: AsyncAnthropic,
        model: str = "claude-sonnet-4-6",
    ):
        self._retriever = retriever
        self._decision  = decision
        self._memory    = memory
        self._client    = client
        self._model     = model

    async def run(
        self,
        question: str,
        top_k: int = 5,
        session_id: str | None = None,
    ) -> QueryResponse:
        start    = time.monotonic()
        accum:   dict[str, _AccumEntry]  = {}   # chunk_id → best-scored entry
        trace:   list[ReasoningStep]     = []
        iters:   list[_IterBuilder]      = []
        current: _IterBuilder | None     = None  # search waiting for its evaluate
        step     = 0

        history  = self._memory.load(session_id) if session_id else []
        messages = self._build_initial_messages(question, history)

        final_answer: dict | None = None
        tool_round = 0

        while tool_round < self.MAX_ITERATIONS:
            response = await self._client.messages.create(
                model=self._model,
                max_tokens=2048,
                system=_SYSTEM,
                tools=_TOOLS,
                messages=messages,
            )

            if response.stop_reason == "end_turn":
                for block in response.content:
                    if hasattr(block, "text") and block.text.strip():
                        final_answer = _parse_json(block.text)
                        break
                break

            if response.stop_reason == "tool_use":
                tool_results = []

                for block in response.content:
                    if block.type != "tool_use":
                        continue
                    step += 1

                    if block.name == "search_knowledge_base":
                        query = str(block.input.get("query", question))
                        k     = min(int(block.input.get("top_k", top_k)), 10)

                        # ── Detailed retrieval (keeps per-signal scores) ──
                        detailed: list[SearchResult] = self._retriever.search_detailed(query, top_k=k)
                        raw_pairs = [(r.chunk, r.rrf_score) for r in detailed]
                        scored    = self._decision.score_chunks_detailed(raw_pairs, query)

                        # Accumulate by chunk_id, keeping best decision_score.
                        for d in scored:
                            cid = d["chunk"].chunk_id
                            if cid not in accum or d["decision_score"] > accum[cid].decision_score:
                                # Find matching vector/bm25 scores from detailed
                                sr = next((r for r in detailed if r.chunk.chunk_id == cid), None)
                                accum[cid] = _AccumEntry(
                                    chunk         = d["chunk"],
                                    vector_score  = sr.vector_score  if sr else 0.0,
                                    bm25_score    = sr.bm25_score    if sr else 0.0,
                                    rrf_score     = d["rrf_score"],
                                    decision_score= d["decision_score"],
                                    term_coverage = d["term_coverage"],
                                    length_ok     = d["length_ok"],
                                )

                        # Build candidates for inspector display.
                        candidates = [
                            RetrievalCandidate(
                                chunk_id     = r.chunk.chunk_id,
                                file         = r.chunk.source_file,
                                preview      = _preview(r.chunk.text),
                                vector_score = r.vector_score,
                                bm25_score   = r.bm25_score,
                                rrf_score    = r.rrf_score,
                            )
                            for r in detailed
                        ]

                        # Start a new iteration builder.
                        current = _IterBuilder(
                            number     = len(iters) + 1,
                            query      = query,
                            candidates = candidates,
                        )

                        trace.append(ReasoningStep(
                            step=step,
                            action="search",
                            query=query,
                            result_count=len(detailed),
                            note=f"Hybrid search: {len(detailed)} candidates",
                        ))

                        tool_results.append({
                            "type":        "tool_result",
                            "tool_use_id": block.id,
                            "content":     _format_chunks(scored),
                        })

                    elif block.name == "evaluate_sufficiency":
                        has_enough = bool(block.input.get("has_enough", False))
                        conf       = float(block.input.get("confidence", 0.0))
                        missing    = str(block.input.get("missing_aspects", "")).strip()

                        if current:
                            current.evaluation      = "sufficient" if has_enough else "insufficient"
                            current.eval_confidence = conf
                            current.missing_aspects = missing or None
                            iters.append(current)
                            current = None

                        note = f"has_enough={has_enough}, confidence={conf:.2f}"
                        if missing:
                            note += f" — missing: {missing}"

                        trace.append(ReasoningStep(
                            step=step,
                            action="evaluate",
                            note=note,
                        ))

                        tool_results.append({
                            "type":        "tool_result",
                            "tool_use_id": block.id,
                            "content":     json.dumps({"acknowledged": True}),
                        })

                messages.append({"role": "assistant", "content": response.content})
                messages.append({"role": "user",      "content": tool_results})
                tool_round += 1

            else:
                logger.warning("Unexpected stop_reason: %s", response.stop_reason)
                break

        # Flush any search that never got its evaluate call.
        if current:
            iters.append(current)

        # ── Build final response ──────────────────────────────────────────────

        top_entries = sorted(
            accum.values(), key=lambda e: e.decision_score, reverse=True
        )[:top_k]

        # Sources for the answer citation block.
        sources = self._decision.build_sources(
            [(e.chunk, e.decision_score) for e in top_entries]
        )

        # RankedChunk list for the decision-engine inspector panel.
        reranked = [
            RankedChunk(
                chunk_id      = e.chunk.chunk_id,
                file          = e.chunk.source_file,
                preview       = _preview(e.chunk.text),
                rrf_score     = e.rrf_score,
                decision_score= e.decision_score,
                term_coverage = e.term_coverage,
                length_ok     = e.length_ok,
            )
            for e in top_entries
        ]

        # Retrieval-side sufficiency evaluation.
        sufficiency = self._decision.evaluate_sufficiency(
            [(e.chunk, e.decision_score) for e in top_entries], question
        )

        # Unpack LLM answer.
        answer_text = "I could not find sufficient information in the knowledge base."
        llm_conf    = 0.0
        key_ctx     = ""
        if final_answer:
            answer_text = final_answer.get("answer", answer_text)
            llm_conf    = float(final_answer.get("confidence", 0.0))
            key_ctx     = final_answer.get("key_context", "")

        blended = round(llm_conf * 0.60 + sufficiency["confidence"] * 0.40, 3)

        latency_ms = round((time.monotonic() - start) * 1000, 1)
        step += 1
        trace.append(ReasoningStep(
            step=step,
            action="synthesize",
            note=(
                f"blended_conf={blended:.3f} "
                f"(llm={llm_conf:.2f}, retrieval={sufficiency['confidence']:.2f}), "
                f"latency={latency_ms:.0f}ms"
            ),
        ))

        if session_id:
            self._memory.append(session_id, "user",      question)
            self._memory.append(session_id, "assistant", answer_text)

        return QueryResponse(
            answer               = answer_text,
            sources              = sources,
            confidence           = blended,
            key_context          = key_ctx,
            reasoning_trace      = trace,
            latency_ms           = latency_ms,
            iterations           = tool_round + 1,
            agent_iterations     = [i.to_schema() for i in iters],
            reranked_chunks      = reranked,
            confidence_breakdown = ConfidenceBreakdown(
                retrieval       = sufficiency["confidence"],
                retrieval_label = sufficiency["label"],
                llm             = llm_conf,
                blended         = blended,
            ),
        )

    # ── Helpers ───────────────────────────────────────────────────────────────

    def _build_initial_messages(self, question: str, history) -> list[dict]:
        msgs = []
        for turn in history[-6:]:
            msgs.append({"role": turn.role, "content": turn.content})
        msgs.append({"role": "user", "content": question})
        return msgs


# ── Module-level helpers ──────────────────────────────────────────────────────

def _preview(text: str, length: int = 220) -> str:
    return text[:length] + "…" if len(text) > length else text


def _format_chunks(scored: list[dict]) -> str:
    if not scored:
        return "No relevant results found."
    parts = [
        f"[{i}] source={d['chunk'].source_file} decision={d['decision_score']:.4f}\n{d['chunk'].text}"
        for i, d in enumerate(scored, 1)
    ]
    return "\n\n---\n\n".join(parts)


def _parse_json(text: str) -> dict | None:
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.MULTILINE)
    text = re.sub(r"\s*```$",          "", text, flags=re.MULTILINE).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return {"answer": text, "confidence": 0.5, "key_context": ""}

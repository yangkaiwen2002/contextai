import json
import os
import re
from typing import List

import anthropic

from ..models.schemas import Chunk, Source

_MODEL = "claude-sonnet-4-6"

# System prompt is static and cached across repeated API calls (prompt caching).
_SYSTEM_PROMPT = """You are ContextAI, an expert document assistant. Your sole purpose is to answer questions based EXCLUSIVELY on the document context provided by the user.

RULES:
1. Answer ONLY using information present in the provided context. Do not use any outside knowledge or make assumptions beyond what the context states.
2. If the answer cannot be found in the context, respond clearly: "I don't have enough information in the provided documents to answer that."
3. Be direct and precise. Lead with the answer, then support it with evidence from the context.
4. Use markdown formatting where it aids clarity: **bold** for key terms, bullet lists for multiple items, headers for structured answers.
5. Never fabricate facts, citations, or details not present in the context.

You MUST respond with valid JSON in exactly this structure (no markdown fences, no extra text):
{
  "answer": "<your answer in markdown format>",
  "confidence": <float 0.0–1.0 reflecting how directly the context supports the answer>,
  "key_context": "<the single most relevant sentence or passage from the context that supports the answer>"
}"""


class LLMService:
    def __init__(self):
        api_key = os.getenv("ANTHROPIC_API_KEY")
        if not api_key:
            raise EnvironmentError(
                "ANTHROPIC_API_KEY is not set. Copy .env.example to .env and add your key."
            )
        self._client = anthropic.Anthropic(api_key=api_key)

    def answer(self, question: str, retrieved: List[tuple[Chunk, float]]) -> dict:
        """
        Build a grounded prompt from retrieved chunks, call Claude, and
        return a structured dict with answer, sources, confidence, key_context.
        """
        # Build numbered, labelled context block.
        context_parts = []
        for idx, (chunk, _score) in enumerate(retrieved, start=1):
            context_parts.append(f"[{idx}] source: {chunk.source_file}\n{chunk.text}")
        context_block = "\n\n---\n\n".join(context_parts)

        user_message = (
            f"Context:\n"
            f"{'─' * 60}\n"
            f"{context_block}\n"
            f"{'─' * 60}\n\n"
            f"Question: {question}\n\n"
            f"Answer ONLY based on the context above."
        )

        response = self._client.messages.create(
            model=_MODEL,
            max_tokens=1024,
            system=[
                # Ephemeral cache keeps the large system prompt warm across calls.
                {
                    "type": "text",
                    "text": _SYSTEM_PROMPT,
                    "cache_control": {"type": "ephemeral"},
                }
            ],
            messages=[{"role": "user", "content": user_message}],
        )

        raw = response.content[0].text.strip()
        parsed = self._parse_json(raw)

        # Build Source objects with 1-based integer chunk_id for display.
        sources: List[Source] = [
            Source(
                file=chunk.source_file,
                chunk_id=idx,
                text=chunk.text[:300] + ("…" if len(chunk.text) > 300 else ""),
                score=round(score, 4),
            )
            for idx, (chunk, score) in enumerate(retrieved, start=1)
        ]

        return {
            "answer": parsed.get("answer", raw),
            "sources": sources,
            "confidence": float(parsed.get("confidence", 0.5)),
            "key_context": parsed.get("key_context", ""),
        }

    @staticmethod
    def _parse_json(text: str) -> dict:
        # Strip markdown code fences if Claude wraps the JSON.
        cleaned = re.sub(r"^```(?:json)?\s*", "", text, flags=re.MULTILINE)
        cleaned = re.sub(r"\s*```$", "", cleaned, flags=re.MULTILINE).strip()
        try:
            return json.loads(cleaned)
        except json.JSONDecodeError:
            return {"answer": text, "confidence": 0.5, "key_context": ""}

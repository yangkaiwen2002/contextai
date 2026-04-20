import json
import os
import re
from typing import List

import anthropic

from ..models.schemas import Chunk, Source

_MODEL = "claude-sonnet-4-6"

_SYSTEM_PROMPT = """You are an expert knowledge assistant. Your job is to answer questions \
strictly based on the provided document context. If the answer cannot be found in the context, \
say so clearly — do not hallucinate.

You MUST respond with valid JSON in exactly this structure (no markdown, no extra text):
{
  "answer": "<comprehensive answer based solely on context>",
  "confidence": <float 0.0–1.0 reflecting how well the context supports the answer>,
  "key_context": "<the single most relevant sentence or passage from context>"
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
        Call Claude with retrieved chunks as context.
        Returns a dict with: answer, sources, confidence, key_context.
        """
        # Build numbered context block from top chunks.
        context_parts = []
        for idx, (chunk, score) in enumerate(retrieved, start=1):
            context_parts.append(
                f"[{idx}] (source: {chunk.source_file})\n{chunk.text}"
            )
        context_block = "\n\n---\n\n".join(context_parts)

        user_message = f"Context:\n\n{context_block}\n\nQuestion: {question}"

        response = self._client.messages.create(
            model=_MODEL,
            max_tokens=1024,
            system=[
                # Cache the static system prompt across repeated calls.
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

        sources: List[Source] = [
            Source(
                chunk_id=chunk.chunk_id,
                source_file=chunk.source_file,
                text=chunk.text[:300] + ("…" if len(chunk.text) > 300 else ""),
                score=round(score, 4),
            )
            for chunk, score in retrieved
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

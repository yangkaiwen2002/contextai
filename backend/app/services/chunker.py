"""Bounded paragraph-aware chunks with exact character offsets."""

import uuid

from ..models.schemas import Chunk


class Chunker:
    def __init__(self, chunk_size=520, overlap=56):
        if not 0 <= overlap < chunk_size:
            raise ValueError("Invalid chunk overlap")
        self.chunk_size, self.overlap = chunk_size, overlap

    def chunk_document(self, text: str, source_file: str) -> list[Chunk]:
        chunks = []
        start = 0
        while start < len(text):
            end = min(len(text), start + self.chunk_size)
            if end < len(text):
                lower = start + max(self.overlap + 1, self.chunk_size // 2)
                for delim in ("\n\n", "\n", "。", ". ", "！", "？", " "):
                    cut = text.rfind(delim, lower, end)
                    if cut >= 0:
                        end = cut + len(delim)
                        break
            raw = text[start:end]
            if raw.strip():
                begin = start + len(raw) - len(raw.lstrip())
                chunks.append(
                    Chunk(
                        chunk_id=str(uuid.uuid4()),
                        source_file=source_file,
                        text=raw.strip(),
                        start_char=begin,
                        end_char=begin + len(raw.strip()),
                    )
                )
            if end >= len(text):
                break
            start = max(start + 1, end - self.overlap)
        return chunks

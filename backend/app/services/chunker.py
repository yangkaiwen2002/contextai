import uuid
from typing import List

from ..models.schemas import Chunk

# Attempt to split on sentence/paragraph boundaries rather than mid-word.
_SENTENCE_ENDINGS = {".", "!", "?", "\n"}


def _find_split_boundary(text: str, ideal_pos: int, search_window: int = 120) -> int:
    """Return the nearest sentence/paragraph boundary around ideal_pos."""
    search_start = max(0, ideal_pos - search_window)
    search_end = min(len(text), ideal_pos + search_window)
    # Prefer a newline boundary first, then sentence-ending punctuation.
    for char in ("\n\n", "\n", ". ", "! ", "? "):
        idx = text.rfind(char, search_start, ideal_pos)
        if idx != -1:
            return idx + len(char)
    return ideal_pos


class Chunker:
    def __init__(self, chunk_size: int = 800, overlap: int = 150):
        self.chunk_size = chunk_size
        self.overlap = overlap

    def chunk_document(self, text: str, source_file: str) -> List[Chunk]:
        """Split text into overlapping chunks with boundary-aware splitting."""
        text = text.strip()
        if not text:
            return []

        chunks: List[Chunk] = []
        start = 0

        while start < len(text):
            end = min(start + self.chunk_size, len(text))

            # Don't boundary-snap on the very last chunk.
            if end < len(text):
                end = _find_split_boundary(text, end)

            chunk_text = text[start:end].strip()
            if chunk_text:
                chunks.append(
                    Chunk(
                        chunk_id=str(uuid.uuid4()),
                        source_file=source_file,
                        text=chunk_text,
                        start_char=start,
                        end_char=end,
                    )
                )

            # Advance by chunk_size minus overlap, but snap to a boundary.
            next_start = end - self.overlap
            if next_start <= start:
                # Safety: always make forward progress.
                next_start = start + max(1, self.chunk_size - self.overlap)
            start = next_start

        return chunks

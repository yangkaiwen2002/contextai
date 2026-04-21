from __future__ import annotations

from ..models.schemas import Chunk
from ..services.chunker import Chunker
from ..services.store import Store
from .embedder import Embedder, get_embedder

_chunker = Chunker()


class Ingestor:
    """
    Orchestrates the full ingestion pipeline:
      raw text → chunks → embeddings → persistent store
    """

    def __init__(self, store: Store, embedder: Embedder | None = None):
        self.store = store
        self.embedder = embedder or get_embedder()

    def ingest(self, filename: str, content: str) -> list[Chunk]:
        # Remove stale chunks before re-indexing (idempotent uploads).
        self.store.remove_chunks_for_file(filename)

        chunks = _chunker.chunk_document(content, filename)
        if not chunks:
            return []

        embeddings = self.embedder.embed([c.text for c in chunks])

        for chunk, emb in zip(chunks, embeddings):
            chunk.embedding = emb.tolist()

        self.store.append_chunks(chunks)
        return chunks

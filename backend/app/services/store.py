import json
import os
from pathlib import Path
from typing import List, Set

from ..models.schemas import Chunk

# Resolve data directory relative to this file's location: backend/app/services/ -> backend/data/
_BASE_DIR = Path(__file__).parent.parent.parent / "data"
_DOCS_DIR = _BASE_DIR / "documents"
_INDEX_FILE = _BASE_DIR / "index" / "chunks.json"


class Store:
    def __init__(self):
        _DOCS_DIR.mkdir(parents=True, exist_ok=True)
        _INDEX_FILE.parent.mkdir(parents=True, exist_ok=True)

    # --- chunk persistence ---

    def save_chunks(self, chunks: List[Chunk]) -> None:
        with open(_INDEX_FILE, "w", encoding="utf-8") as f:
            json.dump([c.model_dump() for c in chunks], f, indent=2, ensure_ascii=False)

    def load_chunks(self) -> List[Chunk]:
        if not _INDEX_FILE.exists():
            return []
        with open(_INDEX_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        return [Chunk(**item) for item in data]

    def append_chunks(self, new_chunks: List[Chunk]) -> None:
        existing = self.load_chunks()
        existing.extend(new_chunks)
        self.save_chunks(existing)

    def remove_chunks_for_file(self, filename: str) -> None:
        chunks = [c for c in self.load_chunks() if c.source_file != filename]
        self.save_chunks(chunks)

    # --- document persistence ---

    def save_document(self, filename: str, content: bytes) -> Path:
        path = _DOCS_DIR / filename
        path.write_bytes(content)
        return path

    def list_documents(self) -> List[str]:
        return [p.name for p in _DOCS_DIR.iterdir() if p.is_file()]

    # --- stats ---

    def stats(self) -> dict:
        chunks = self.load_chunks()
        unique_sources: Set[str] = {c.source_file for c in chunks}
        return {
            "documents_indexed": len(unique_sources),
            "total_chunks": len(chunks),
        }

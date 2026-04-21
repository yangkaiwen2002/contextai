from __future__ import annotations

import json
import uuid
from pathlib import Path

from ..models.schemas import ConversationTurn

_MEMORY_DIR = Path(__file__).parent.parent.parent / "data" / "memory"

# Keep the last N turns (each turn = one message).
_MAX_TURNS = 20


class MemoryStore:
    """
    File-backed conversation memory keyed by session_id.

    Each session is a JSON file of ConversationTurn objects.  Capped at
    _MAX_TURNS to bound token usage when history is injected into prompts.
    """

    def __init__(self):
        _MEMORY_DIR.mkdir(parents=True, exist_ok=True)

    # ── public API ──────────────────────────────────────────────────────────

    @staticmethod
    def new_session() -> str:
        return str(uuid.uuid4())

    def load(self, session_id: str) -> list[ConversationTurn]:
        path = self._path(session_id)
        if not path.exists():
            return []
        data = json.loads(path.read_text(encoding="utf-8"))
        return [ConversationTurn(**t) for t in data]

    def append(self, session_id: str, role: str, content: str) -> None:
        history = self.load(session_id)
        history.append(ConversationTurn(role=role, content=content))
        history = history[-_MAX_TURNS:]
        self._path(session_id).write_text(
            json.dumps([t.model_dump() for t in history], indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

    def clear(self, session_id: str) -> None:
        path = self._path(session_id)
        if path.exists():
            path.unlink()

    # ── internal ────────────────────────────────────────────────────────────

    def _path(self, session_id: str) -> Path:
        # Sanitise to prevent path traversal.
        safe = "".join(c for c in session_id if c.isalnum() or c == "-")
        return _MEMORY_DIR / f"{safe}.json"

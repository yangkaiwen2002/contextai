from __future__ import annotations

from fastapi import APIRouter, HTTPException

from ..memory.memory_store import MemoryStore
from ..models.schemas import MemoryResponse

router = APIRouter()

_memory = MemoryStore()


@router.post("/memory/session")
def new_session() -> dict:
    """Create a new conversation session and return its ID."""
    return {"session_id": _memory.new_session()}


@router.get("/memory/{session_id}", response_model=MemoryResponse)
def get_session(session_id: str) -> MemoryResponse:
    """Return the conversation history for a session."""
    history = _memory.load(session_id)
    if not history:
        raise HTTPException(status_code=404, detail="Session not found or empty.")
    return MemoryResponse(
        session_id=session_id,
        history=history,
        turn_count=len(history),
    )


@router.delete("/memory/{session_id}")
def clear_session(session_id: str) -> dict:
    """Delete all conversation history for a session."""
    _memory.clear(session_id)
    return {"cleared": True, "session_id": session_id}

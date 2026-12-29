from __future__ import annotations

from fastapi import APIRouter, HTTPException, UploadFile

from ..models.schemas import UploadResponse
from ..pipeline.embedder import get_embedder
from ..pipeline.ingestor import Ingestor
from ..services.store import Store

router = APIRouter()

_store = Store()
_ingestor = Ingestor(store=_store, embedder=get_embedder())

_ALLOWED_EXTENSIONS = {".txt", ".md"}
_MAX_FILE_SIZE = 5 * 1024 * 1024  # 5 MB


@router.post("/upload", response_model=UploadResponse)
async def upload_document(file: UploadFile):
    """Ingest a .txt or .md document: chunk → embed → store."""
    if not file.filename or "/" in file.filename or chr(92) in file.filename:
        raise HTTPException(400, "Invalid filename")
    suffix = ("." + file.filename.rsplit(".", 1)[-1].lower()) if "." in file.filename else ""
    if suffix not in _ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type '{suffix}'. Only .txt and .md are accepted.",
        )

    raw = await file.read(_MAX_FILE_SIZE + 1)
    if len(raw) > _MAX_FILE_SIZE:
        raise HTTPException(status_code=413, detail="File exceeds the 5 MB limit.")
    if not raw.strip():
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")

    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        raise HTTPException(status_code=400, detail="File must be valid UTF-8 text.")

    _store.save_document(file.filename, raw)
    chunks = _ingestor.ingest(file.filename, text)

    return UploadResponse(
        filename=file.filename,
        chunks_created=len(chunks),
        message=f"'{file.filename}' indexed into {len(chunks)} chunks with embeddings.",
    )

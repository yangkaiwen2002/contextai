from fastapi import APIRouter, HTTPException, UploadFile, File

from ..models.schemas import UploadResponse
from ..services.chunker import Chunker
from ..services.store import Store

router = APIRouter()

_store = Store()
_chunker = Chunker()

_ALLOWED_EXTENSIONS = {".txt", ".md"}
_MAX_FILE_SIZE = 5 * 1024 * 1024  # 5 MB


@router.post("/upload", response_model=UploadResponse)
async def upload_document(file: UploadFile = File(...)):
    """Upload a .txt or .md document, chunk it, and add chunks to the local index."""
    suffix = "." + file.filename.rsplit(".", 1)[-1].lower() if "." in file.filename else ""
    if suffix not in _ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type '{suffix}'. Only .txt and .md are accepted.",
        )

    content = await file.read()
    if len(content) > _MAX_FILE_SIZE:
        raise HTTPException(status_code=413, detail="File exceeds the 5 MB limit.")
    if not content.strip():
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")

    try:
        text = content.decode("utf-8")
    except UnicodeDecodeError:
        raise HTTPException(status_code=400, detail="File must be valid UTF-8 text.")

    # Remove any existing chunks for this file before re-indexing.
    _store.remove_chunks_for_file(file.filename)
    _store.save_document(file.filename, content)

    chunks = _chunker.chunk_document(text, file.filename)
    _store.append_chunks(chunks)

    return UploadResponse(
        filename=file.filename,
        chunks_created=len(chunks),
        message=f"'{file.filename}' uploaded and indexed into {len(chunks)} chunks.",
    )

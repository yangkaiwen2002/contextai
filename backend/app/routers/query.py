from fastapi import APIRouter, HTTPException

from ..models.schemas import QueryRequest, QueryResponse
from ..services.llm import LLMService
from ..services.retriever import Retriever
from ..services.store import Store

router = APIRouter()

_store = Store()
_llm = LLMService()


@router.post("/query", response_model=QueryResponse)
async def query_documents(request: QueryRequest):
    """
    Retrieve top-k relevant chunks via TF-IDF, then answer the question using Claude.
    """
    chunks = _store.load_chunks()
    if not chunks:
        raise HTTPException(
            status_code=400,
            detail="No documents have been uploaded yet. Please upload at least one document first.",
        )

    retriever = Retriever(chunks)
    retrieved = retriever.retrieve(request.question, top_k=request.top_k)

    if not retrieved:
        raise HTTPException(
            status_code=404,
            detail="No relevant chunks found for the given question.",
        )

    result = _llm.answer(request.question, retrieved)
    return QueryResponse(**result)

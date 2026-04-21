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
    Retrieve top-k relevant chunks via TF-IDF, then generate a grounded
    answer using Claude. Returns answer, sources, confidence, and key context.
    """
    chunks = _store.load_chunks()
    if not chunks:
        raise HTTPException(
            status_code=400,
            detail="No documents have been indexed yet. Upload at least one document first.",
        )

    retriever = Retriever(chunks)
    retrieved = retriever.retrieve(request.query, top_k=request.top_k)

    if not retrieved:
        raise HTTPException(
            status_code=404,
            detail="No relevant chunks found for the given query.",
        )

    result = _llm.answer(request.query, retrieved)
    return QueryResponse(**result)

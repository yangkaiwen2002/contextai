from pydantic import BaseModel, Field
from typing import List


class Chunk(BaseModel):
    chunk_id: str
    source_file: str
    text: str
    start_char: int
    end_char: int


class UploadResponse(BaseModel):
    filename: str
    chunks_created: int
    message: str


class QueryRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=2000)
    top_k: int = Field(default=5, ge=1, le=20)


class Source(BaseModel):
    chunk_id: str
    source_file: str
    text: str
    score: float


class QueryResponse(BaseModel):
    answer: str
    sources: List[Source]
    confidence: float
    key_context: str


class HealthResponse(BaseModel):
    status: str
    documents_indexed: int
    total_chunks: int

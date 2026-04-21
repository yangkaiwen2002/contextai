from __future__ import annotations

from contextlib import asynccontextmanager

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

# Load .env before any service imports so ANTHROPIC_API_KEY is present.
load_dotenv()

from .evaluation.evaluator import Evaluator
from .models.schemas import HealthResponse
from .routers import documents, memory, query
from .services.store import Store

_store = Store()
_evaluator = Evaluator()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Ensure all data directories exist before first request.
    _store  # triggers Store.__init__ which calls mkdir
    yield


app = FastAPI(
    title="ContextAI",
    description=(
        "Production-grade AI knowledge assistant: "
        "hybrid retrieval, agent reasoning loop, session memory, and evaluation."
    ),
    version="3.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(documents.router, prefix="/api", tags=["Documents"])
app.include_router(query.router,     prefix="/api", tags=["Query"])
app.include_router(memory.router,    prefix="/api", tags=["Memory"])


@app.get("/health", response_model=HealthResponse, tags=["Health"])
async def health():
    return HealthResponse(status="healthy", **_store.stats())


@app.get("/api/metrics", tags=["Evaluation"])
async def metrics():
    """Aggregate query metrics: confidence, latency, iteration rate."""
    return _evaluator.summary_stats()

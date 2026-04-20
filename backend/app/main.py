from contextlib import asynccontextmanager

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

# Load .env before any service module imports so ANTHROPIC_API_KEY is available.
load_dotenv()

from .models.schemas import HealthResponse
from .routers import documents, query
from .services.store import Store

_store = Store()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Ensure data directories exist on startup.
    _store  # instantiation already creates dirs
    yield


app = FastAPI(
    title="AI Knowledge Assistant",
    description="Upload documents, retrieve relevant context, and ask questions grounded in your knowledge base.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Restrict to your frontend origin in production.
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(documents.router, prefix="/api", tags=["Documents"])
app.include_router(query.router, prefix="/api", tags=["Query"])


@app.get("/health", response_model=HealthResponse, tags=["Health"])
async def health():
    stats = _store.stats()
    return HealthResponse(status="healthy", **stats)

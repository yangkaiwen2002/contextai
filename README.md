# ContextAI

> Production-grade AI knowledge assistant — hybrid retrieval, agent reasoning loop, session memory, and evaluation.

---

## Quick Start

```bash
git clone <repo-url> && cd contextai
./run.sh
```

The script handles everything: virtual environment, dependencies, backend, and frontend. On first run it will prompt you to add your Anthropic API key to `backend/.env`.

```
ANTHROPIC_API_KEY=sk-ant-...
```

Get a key at [console.anthropic.com](https://console.anthropic.com), then run `./run.sh` again.

| URL | Purpose |
|-----|---------|
| `http://localhost:3000` | Chat UI |
| `http://localhost:8000/docs` | Interactive API docs |
| `http://localhost:8000/api/metrics` | Query metrics |

Or use the Makefile:

```bash
make dev     # start everything
make stop    # kill running services
make clean   # wipe venv + data and start fresh
```

---

## Architecture

```
┌──────────────────────────────────────────────────────────────────────┐
│                         Browser (Frontend)                           │
│   Chat UI  ·  Reasoning Trace  ·  Source Scores  ·  Confidence Bar  │
└──────────────────────────────┬───────────────────────────────────────┘
                               │  HTTP / REST
┌──────────────────────────────▼───────────────────────────────────────┐
│                         FastAPI Backend                              │
│                                                                      │
│  POST /api/upload         POST /api/query        GET /api/metrics    │
│        │                        │                                    │
│ ┌──────▼────────┐         ┌─────▼──────────────────────────────┐    │
│ │   Ingestor    │         │            Agent Loop               │    │
│ │  chunk→embed  │         │  plan → search → evaluate → answer  │    │
│ │  →store       │         └─────┬──────────────────────────────-┘    │
│ └──────┬────────┘               │ tools                              │
│        │                  ┌─────▼──────────────────────────────┐    │
│  ┌─────▼──────┐           │       HybridRetriever               │    │
│  │  Embedder  │           │  FAISS (dense) + BM25 (sparse)      │    │
│  │ MiniLM-L6  │           │  fused via Reciprocal Rank Fusion   │    │
│  └─────┬──────┘           └─────┬──────────────────────────────┘    │
│        │ embeddings             │ chunks + scores                    │
│  ┌─────▼──────────────────┐    │                                    │
│  │   Store  (JSON index)  │◄───┘                                    │
│  └────────────────────────┘     │                                    │
│                           ┌─────▼──────────────────────────────┐    │
│                           │       DecisionEngine                │    │
│                           │  score · sufficiency · rank         │    │
│                           └─────┬──────────────────────────────┘    │
│                                 │ context                            │
│                           ┌─────▼──────────────────────────────┐    │
│                           │    Claude (claude-sonnet-4-6)        │    │
│                           │    structured JSON answer            │    │
│                           └─────┬──────────────────────────────┘    │
│                                 │                                    │
│  ┌─────────────────────┐  ┌─────▼──────────────────────────────┐    │
│  │   MemoryStore       │  │         Evaluator                   │    │
│  │  session history    │  │  latency · confidence · JSONL log   │    │
│  └─────────────────────┘  └────────────────────────────────────┘    │
└──────────────────────────────────────────────────────────────────────┘
```

---

## How It Works

### 1. Ingestion pipeline
Uploaded documents are chunked with boundary-aware splitting (paragraph → sentence → word), then embedded with `all-MiniLM-L6-v2` via `sentence-transformers`. Both the text chunks and their 384-dimensional embeddings are stored to disk.

### 2. Hybrid retrieval
Each query hits two retrievers in parallel:
- **Dense** — FAISS `IndexFlatIP` (cosine similarity on normalised embeddings)
- **Sparse** — BM25Okapi (exact keyword matching)

Results are combined with **Reciprocal Rank Fusion** (RRF), which merges ranked lists without requiring score normalisation.

### 3. Decision engine
A pure-Python scoring layer re-ranks fused results using three explicit signals: retrieval score, query term coverage, and chunk length. It also evaluates *retrieval sufficiency* — whether the top chunks likely contain enough information to answer the query. This logic is in code, not hidden inside a prompt.

### 4. Agent loop
Claude drives the reasoning loop via tool use:

```
user question
    │
    ▼
search_knowledge_base(query)   ← hybrid retrieval
    │
    ▼
evaluate_sufficiency()         ← should we search again?
    │ no
    ▼
search_knowledge_base(refined) ← optional second search
    │
    ▼
final JSON answer: {answer, confidence, key_context}
```

The agent can iterate up to 3 times. Each tool call is captured in a `reasoning_trace` returned to the frontend.

### 5. Memory
Conversations are persisted per `session_id` as JSON files. The last 6 turns are injected into the agent's message history, enabling follow-up questions.

### 6. Evaluation
Every query writes a `QueryTrace` to `backend/data/logs/query_traces.jsonl`:
- query text, latency, confidence, iteration count, retrieval scores, answer length

Aggregate stats are available at `GET /api/metrics`.

---

## Project Structure

```
contextai/
├── run.sh                        ← one-command startup
├── Makefile                      ← make dev / stop / clean
├── backend/
│   ├── app/
│   │   ├── main.py               ← FastAPI app, CORS, lifespan
│   │   ├── pipeline/
│   │   │   ├── embedder.py       ← sentence-transformers singleton
│   │   │   └── ingestor.py       ← chunk → embed → store
│   │   ├── retrieval/
│   │   │   ├── vector_store.py   ← FAISS dense index
│   │   │   ├── bm25_retriever.py ← BM25 sparse index
│   │   │   └── hybrid_retriever.py ← RRF fusion
│   │   ├── agent/
│   │   │   └── agent.py          ← Claude tool-use loop
│   │   ├── decision/
│   │   │   └── decision_engine.py ← explicit scoring + sufficiency
│   │   ├── memory/
│   │   │   └── memory_store.py   ← session-based conversation history
│   │   ├── evaluation/
│   │   │   └── evaluator.py      ← JSONL trace logging + metrics
│   │   ├── routers/
│   │   │   ├── documents.py      ← POST /api/upload
│   │   │   ├── query.py          ← POST /api/query
│   │   │   └── memory.py         ← /api/memory/*
│   │   ├── services/
│   │   │   ├── chunker.py        ← boundary-aware overlapping chunker
│   │   │   ├── store.py          ← JSON persistence layer
│   │   │   └── llm.py            ← AsyncAnthropic singleton
│   │   └── models/
│   │       └── schemas.py        ← Pydantic models
│   ├── data/                     ← gitignored; created at runtime
│   │   ├── documents/
│   │   ├── index/
│   │   ├── memory/
│   │   └── logs/
│   ├── requirements.txt
│   └── .env.example
├── frontend/
│   ├── index.html
│   ├── style.css
│   └── script.js
└── README.md
```

---

## API Reference

### Upload a document

```bash
curl -X POST http://localhost:8000/api/upload \
  -F "file=@my_doc.txt"
```

```json
{
  "filename": "my_doc.txt",
  "chunks_created": 14,
  "message": "'my_doc.txt' indexed into 14 chunks with embeddings."
}
```

### Query

```bash
curl -X POST http://localhost:8000/api/query \
  -H "Content-Type: application/json" \
  -d '{"query": "What are the main conclusions?", "top_k": 5}'
```

```json
{
  "answer": "The main conclusions are...",
  "sources": [
    { "chunk_id": "uuid", "file": "my_doc.txt", "preview": "...", "score": 0.741 }
  ],
  "confidence": 0.86,
  "key_context": "The most relevant excerpt...",
  "reasoning_trace": [
    { "step": 1, "action": "search",    "query": "main conclusions", "result_count": 5 },
    { "step": 2, "action": "evaluate",  "note": "has_enough=true, confidence=0.88" },
    { "step": 3, "action": "synthesize","note": "confidence=0.860, latency=2341ms" }
  ],
  "latency_ms": 2341.0,
  "iterations": 1
}
```

### Session (multi-turn memory)

```bash
# Create a session
curl -X POST http://localhost:8000/api/memory/session
# → {"session_id": "abc123..."}

# Pass it with subsequent queries
curl -X POST http://localhost:8000/api/query \
  -H "Content-Type: application/json" \
  -d '{"query": "Tell me more about that", "session_id": "abc123..."}'

# View history
curl http://localhost:8000/api/memory/abc123...

# Clear session
curl -X DELETE http://localhost:8000/api/memory/abc123...
```

### Metrics

```bash
curl http://localhost:8000/api/metrics
```

```json
{
  "total_queries": 42,
  "avg_confidence": 0.783,
  "avg_latency_ms": 2180.4,
  "p95_latency_ms": 4120.0,
  "avg_iterations": 1.24,
  "multi_iteration_rate": 0.214
}
```

---

## Tech Stack

| Layer | Technology |
|---|---|
| Backend | Python 3.11+, FastAPI, Uvicorn |
| Embeddings | `sentence-transformers` · `all-MiniLM-L6-v2` (384-dim) |
| Dense retrieval | FAISS `IndexFlatIP` |
| Sparse retrieval | BM25Okapi (`rank-bm25`) |
| Fusion | Reciprocal Rank Fusion |
| LLM / Agent | Anthropic `claude-sonnet-4-6` · tool use |
| Frontend | HTML5 / CSS3 / Vanilla JS |
| Storage | Local JSON + filesystem (no external DB required) |

---

## Requirements

- Python 3.11+
- An Anthropic API key ([console.anthropic.com](https://console.anthropic.com))
- macOS (the `open` command is used to launch the browser; Linux users can comment that line out in `run.sh`)

---

## License

MIT

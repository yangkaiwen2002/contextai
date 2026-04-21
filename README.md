# ContextAI

> A lightweight AI system that retrieves and reasons over documents to provide grounded, source-aware answers.

ContextAI is a retrieval-augmented generation (RAG) system built for clarity and extensibility. Upload your knowledge documents, ask questions in a chat interface, and receive answers that are strictly grounded in your content — with every response citing its sources.

---

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                        Frontend (Browser)                    │
│         Chat UI  ·  Upload Panel  ·  Markdown Renderer      │
└────────────────────────┬────────────────────────────────────┘
                         │  HTTP / REST
┌────────────────────────▼────────────────────────────────────┐
│                    FastAPI Backend                           │
│                                                             │
│   POST /api/upload          POST /api/query                 │
│        │                         │                          │
│   ┌────▼──────┐           ┌──────▼──────┐                  │
│   │  Chunker  │           │  Retriever  │                   │
│   │           │           │  (TF-IDF)   │                   │
│   └────┬──────┘           └──────┬──────┘                  │
│        │ chunks                  │ top-k chunks             │
│   ┌────▼──────────────────┐      │                          │
│   │   Store (JSON Index)  │◄─────┘                          │
│   └───────────────────────┘      │                          │
│                            ┌─────▼──────┐                   │
│                            │  LLM       │                   │
│                            │  (Claude)  │                   │
│                            └─────┬──────┘                   │
└──────────────────────────────────┼─────────────────────────┘
                                   │
                         ┌─────────▼──────────┐
                         │  Structured Answer  │
                         │  answer · sources   │
                         │  confidence · ctx   │
                         └────────────────────┘
```

---

## Features

- **Chat interface** — minimal ChatGPT-style UI, responses rendered in Markdown
- **Document ingestion** — upload `.txt` and `.md` files via drag-and-drop or file picker
- **Boundary-aware chunking** — splits documents at sentence/paragraph boundaries with configurable overlap
- **TF-IDF retrieval** — bigram-aware cosine similarity, no vector database required
- **Grounded answers** — Claude is instructed to answer *only* from the retrieved context; refuses to hallucinate
- **Source citations** — every response lists which document and chunk it drew from
- **Confidence scoring** — LLM self-reports how well the context supports the answer
- **Prompt caching** — system prompt is cached with `cache_control: ephemeral` to reduce latency and API cost
- **Local-first storage** — no external databases; everything lives in `backend/data/`

---

## Tech Stack

| Layer      | Technology                              |
|------------|-----------------------------------------|
| Backend    | Python 3.11+, FastAPI, Uvicorn          |
| Retrieval  | scikit-learn TF-IDF + cosine similarity |
| LLM        | Anthropic Claude (`claude-sonnet-4-6`)  |
| Frontend   | HTML5 / CSS3 / Vanilla JavaScript       |
| Storage    | Local JSON index + filesystem           |

---

## Project Structure

```
ai-knowledge-assistant/
├── backend/
│   ├── app/
│   │   ├── main.py               # FastAPI app, CORS, lifespan
│   │   ├── routers/
│   │   │   ├── documents.py      # POST /api/upload
│   │   │   └── query.py          # POST /api/query
│   │   ├── services/
│   │   │   ├── chunker.py        # Boundary-aware overlapping chunker
│   │   │   ├── retriever.py      # TF-IDF retrieval with scored results
│   │   │   ├── llm.py            # Claude API, grounding prompt, caching
│   │   │   └── store.py          # JSON persistence layer
│   │   └── models/
│   │       └── schemas.py        # Pydantic models
│   ├── data/
│   │   ├── documents/            # Raw uploaded files (gitignored)
│   │   └── index/                # chunks.json — the retrieval index (gitignored)
│   ├── requirements.txt
│   └── .env.example
├── frontend/
│   ├── index.html                # Two-panel layout: sidebar + chat
│   ├── style.css                 # Dark sidebar, chat bubbles, markdown styles
│   └── script.js                 # Upload flow, query flow, markdown renderer
└── README.md
```

---

## Quick Start

### 1. Install dependencies

```bash
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

### 2. Set your API key

```bash
cp .env.example .env
# Edit .env and set:  ANTHROPIC_API_KEY=sk-ant-...
```

Get a key at [console.anthropic.com](https://console.anthropic.com).

### 3. Start the backend

```bash
# From the backend/ directory
uvicorn app.main:app --reload --port 8000
```

API available at `http://localhost:8000` · Interactive docs at `http://localhost:8000/docs`

### 4. Open the frontend

```bash
# Option A — open directly
open ../frontend/index.html

# Option B — serve with Python (avoids browser file:// restrictions)
python3 -m http.server 3000 --directory ../frontend
# Visit http://localhost:3000
```

---

## API Reference

| Method | Endpoint       | Description                                  |
|--------|----------------|----------------------------------------------|
| GET    | `/health`      | Status, document count, chunk count          |
| POST   | `/api/upload`  | Upload a `.txt` or `.md` file                |
| POST   | `/api/query`   | Ask a question; returns grounded answer      |

### Upload

```bash
curl -X POST http://localhost:8000/api/upload \
  -F "file=@my_doc.txt"
```

```json
{
  "filename": "my_doc.txt",
  "chunks_created": 12,
  "message": "'my_doc.txt' uploaded and indexed into 12 chunks."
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
    { "file": "my_doc.txt", "chunk_id": 1, "text": "...", "score": 0.612 },
    { "file": "notes.md",   "chunk_id": 3, "text": "...", "score": 0.487 }
  ],
  "confidence": 0.88,
  "key_context": "The single most relevant sentence from the retrieved context."
}
```

---

## How It Works

**1. Ingest**
Uploaded files are saved to `backend/data/documents/`. The `Chunker` splits each document into overlapping segments (~800 chars, 150-char overlap) using boundary-aware splitting — it looks for paragraph breaks and sentence endings rather than cutting mid-word.

**2. Index**
Chunks are stored as JSON in `backend/data/index/chunks.json`. Each chunk carries: `chunk_id` (UUID), `source_file`, `text`, `start_char`, `end_char`. Re-uploading a file removes its old chunks before re-indexing, keeping the index idempotent.

**3. Retrieve**
On each query, all chunks are loaded and fit into a `TfidfVectorizer` (bigrams, sublinear TF). The user's question is vectorized against the same vocabulary and ranked by cosine similarity. The top-k chunks are returned with their scores.

**4. Answer**
Retrieved chunks are assembled into a numbered, labelled context block and sent to Claude with an explicit grounding prompt:
> *"Answer ONLY using information present in the provided context. If the answer cannot be found, say so."*

Claude returns structured JSON with `answer`, `confidence`, and `key_context`. The system prompt is marked `cache_control: ephemeral` so repeated calls reuse the cached tokens.

---

## Future Improvements

| Area | Idea |
|------|------|
| Retrieval | Swap TF-IDF for dense embeddings (OpenAI, `sentence-transformers`) |
| Storage | Replace JSON index with pgvector or Chroma for scale |
| Chunking | Semantic chunking using sentence boundary detection |
| Auth | Add API key or session-based auth for multi-user deployments |
| Streaming | Stream Claude's response token-by-token to the chat UI |
| Multi-turn | Pass conversation history for follow-up question support |
| Reranking | Add a cross-encoder reranker pass after TF-IDF retrieval |

---

## License

MIT

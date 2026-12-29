# ContextAI

A local document assistant for comparing a file with reference material and checking where an answer came from. Upload a meeting record, a report, a contract or a technical specification. Ask a follow-up question, inspect the ranking signals and open the passage behind a claim.

The Chinese-language workspace supports English and Chinese questions. It includes 13 fictional documents across eight scenarios and 80 reference entries. The application runs as a single-user workspace on localhost.

## Quick start

Use Python 3.11 or 3.12. A clean install supports keyword retrieval and exact passage excerpts without an API key.

```bash
git clone https://github.com/yangkaiwen2002/contextai.git
cd contextai
./run.sh
```

Open [the workspace](http://127.0.0.1:8011) or [the interactive API](http://127.0.0.1:8011/docs). Use Ctrl+C to stop the service. Set `CONTEXTAI_PORT` to change the port. If you already have a v3 virtual environment, install the new requirements into it before starting.

### Try the workflow

1. Open **会议纪要** and select the first question. Click the numbered reference to view the passage. Ask who owns the regression test.
2. In **技术文档**, compare the same HTTP 429 question on v1 and v2. The product limits are fictional. The HTTP definition comes from [RFC 6585](https://www.rfc-editor.org/rfc/rfc6585.html#section-4). Open **联网搜索** to inspect the public query and source checks.
3. In **供应商报价**, ask who ultimately signed. No signatory is specified. Check whether the system declines to invent a name.
4. Open **知识库** to search independently, or add your own reference material. Pick **检索评估** to rerun the benchmark.

Files may be UTF-8 Markdown, plain text, text-based PDF or DOCX. The limits are 8 MB, 180,000 extracted characters, 720 passages and 120 PDF pages per file. Scans require prior OCR. DOCX extraction reads the main text and does not reproduce page layout.

## Models

Copy `backend/.env.example` to `backend/.env` and configure only the models you intend to use. Restart after any changes. Model weights are local dependencies and are excluded from Git.

| Component | Setup |
| --- | --- |
| Qwen3 generation | Install `backend/requirements-local.txt` in the app environment. Set `CONTEXTAI_CHAT_MODEL` to an absolute path to a Qwen3 4B instruction GGUF file, or place it at `.runtime/chat.gguf`. The runtime uses llama.cpp and a JSON grammar. |
| Qwen3 retrieval | Point `CONTEXTAI_EMBED_MODEL` to a local [Qwen3-Embedding-4B](https://huggingface.co/Qwen/Qwen3-Embedding-4B) directory in Sentence Transformers format. Set `CONTEXTAI_EMBED_PYTHON` to the Python executable in an environment with sentence-transformers and torch. Set `CONTEXTAI_EMBED_DEVICE` to auto, mps, cuda or cpu. |
| OpenAI | Set `OPENAI_API_KEY` and optionally `OPENAI_MODEL`. The provider uses the [Responses API](https://developers.openai.com/api/docs/guides/structured-outputs) with a strict JSON schema and store disabled. Select it explicitly in the model menu. |
| Anthropic | Set `ANTHROPIC_API_KEY` and optionally `ANTHROPIC_MODEL`. The Messages adapter requests a structured citation tool result. |
| Excerpts | Select **原文摘录** to inspect retrieved text without calling a generative model. |

Example embedding environment, separate from the web process:

```bash
python3 -m venv .runtime/encoder
.runtime/encoder/bin/python -m pip install sentence-transformers torch
export CONTEXTAI_EMBED_PYTHON="$PWD/.runtime/encoder/bin/python"
export CONTEXTAI_EMBED_MODEL="/absolute/path/to/Qwen3-Embedding-4B"
backend/.venv/bin/python -m pip install -r backend/requirements-local.txt
```

## How an answer is built

- **Scope.** The router looks for relevant fields such as rental property location, cost-centre office, API version and warranty plan. It limits the candidate set before ranking. Ambiguous locations leave regional rules out. Review or change the scope using the pencil on uploaded documents. General documents use their text and matching personal references.
- **Knowledge.** The catalog contains 24 summaries of public housing rules, 22 engineering standards and 34 fictional workplace, product and API policies. Sample policies are excluded from real uploads. Uploaded references remain separate from examples. See [the catalog](backend/knowledge).
- **Retrieval.** Chinese and English BM25, normalized dense vectors or reciprocal rank fusion with k=60. For small libraries, dense search uses exact NumPy similarity. Local Qwen3-Embedding-4B produces 2,560 dimensions. The offline worker caches vectors by model and text fingerprint. A follow-up heuristic can include the last question from the same document and session.
- **Web.** Enabled by default in the UI. A public vocabulary produces topic labels instead of sending the full document or private question to Bing. An explicit custom search string is sent verbatim. If no eligible terms are found, automatic discovery is skipped. Availability and coverage depend on the regional search feed. Search results are leads. Only matching excerpts from scoped HTTPS hosts enter the evidence pool. Original URLs from the catalog can also be checked independently.
- **Verification.** The source panel distinguishes matched text, an unavailable page and no matching text. It shows the checked URL, excerpt and time. The page cache lasts up to 15 minutes. A secondary guide is labelled separately when the primary page is inaccessible. A textual match does not establish that all claims are true, current or applicable. The catalog is a snapshot. Check the full source before relying on a legal interpretation.
- **Generation.** Only retrieved passages are passed as evidence. The backend checks citation IDs and unsupported numeric literals. It cannot prove semantic entailment. Narrow deterministic comparisons flag certain differences in deposit periods and hotel caps when both sources contain comparable values. They are presented separately from the model answer.

## API and tests

```bash
make setup
make test
make lint

# With the server running, try a question with no cloud requests
curl -s http://127.0.0.1:8011/api/query \
  -H 'Content-Type: application/json' \
  -d '{"doc_id":"project-notes","query":"谁负责批量导入回归测试？","provider":"extract","mode":"keyword","online":false}'
curl -s -X POST 'http://127.0.0.1:8011/api/evaluation?mode=keyword'
```

| Route | Purpose |
| --- | --- |
| GET /api/workspace | Document inventory and available models |
| POST /api/upload | Multipart file, role document or reference |
| GET /api/documents/{id} | Extracted pages, passages, scoped references and history |
| PATCH /api/documents/{id} | Correct topic and scope, invalidate affected history |
| GET /api/knowledge | Search the catalog by q, topic, scope and mode |
| POST /api/query/stream | NDJSON events for scope, retrieval, online evidence and answer |
| POST /api/verify/{id} | Check a registered source, without accepting a user-provided URL |
| GET /api/metrics | Counts and mean latency of retained turns |

The [evaluation set](backend/app/evaluation/benchmark.py) has 16 bilingual questions, each with one target reference. Recall@3 counts questions where that item ranks in the top three. MRR@3 averages reciprocal ranks with zero for misses. These are small, in-domain regression tests. They do not measure answer accuracy. The experiment report under the sample documents contains fictional data unrelated to this benchmark.

## Local data and deployment

The server binds to loopback. It has no multi-user authentication. Keep it off the public Internet. Text, history, citations and search result snapshots are stored locally in `backend/data/workspace.sqlite3`. Deleting a file removes associated turns and clears the vector cache. Selecting a cloud model sends the question, applicable follow-up context and relevant passages to that provider. To work offline, use a local model or excerpts and disable **联网搜索**.

Version 4 uses a new SQLite workspace and requires a document ID in each query. Earlier v3 JSON files are untouched. Re-upload files to use them in the new workspace. The legacy agent API remains separate in `app.legacy` with additional dependencies and requires a configured embedding environment. Do not mix old MiniLM vectors and Qwen vectors in one index.

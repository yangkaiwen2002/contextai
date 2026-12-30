# ContextAI

ContextAI helps people who find contracts and notices hard to read. Upload a document and get a short, plain-language reading guide in Chinese. Each point explains what the words mean, suggests a next step, gives a question to ask the other party, and links to the original passage. The first screen works without typing a question.

The single-user workspace runs on localhost. It includes 14 fictional documents and 80 reference entries. Follow-up questions can use English or Chinese.

## Quick start

Use Python 3.11 or 3.12. A clean install supports keyword retrieval and exact passage excerpts without an API key.

```bash
git clone https://github.com/yangkaiwen2002/contextai.git
cd contextai
./run.sh
```

Open [the workspace](http://127.0.0.1:8011) or [the interactive API](http://127.0.0.1:8011/docs). Use Ctrl+C to stop the service. Set `CONTEXTAI_PORT` to change the port. If you already have a v3 virtual environment, install the new requirements into it before starting.

### Try the workflow

1. Try **租房合同** for a filled fictional lease. Or download the [Beijing housing lease template](https://www.beijing.gov.cn/fwcj/attachments/67c01d8441ecec12898c8d92.pdf) from the municipal website and upload it with **上传文件，帮我读**. Compare the payment fields with the filled example. An option printed on a form can still be unselected.
2. Start on the overview. It puts unresolved items first, with a short summary beside each one. Select **选问题，整理成一段话** to choose questions, edit a draft and copy it. The app does not send messages. A file with just one point opens directly on that point.
3. Open a point. Use **对照原文** to inspect the passage in context. **大字** increases text size. **读给我听** reads the overview, a point or an answer if the device has a local Chinese voice. **办事清单** opens a printable checklist. Checkmarks stay in the browser. Older checkmarks stored by position cannot safely be matched to reordered points and need to be checked again.
4. **再讲细一点** requests an optional local model explanation. **接着问** offers a suggested question or accepts your own. Try **只看这份文件** on a blank field. Then select **文件、知识库和联网搜索** to compare the contract with regional material. Expand the sources below an answer. **完整对话和来源** shows the full search history for that conversation. **改问整份文件** clears the selected point while keeping the search preference.
5. Try **小区通知**, **产品保修** or **出差报销**. Technical documents open directly in the question interface. Open **知识库** to browse sources, or **更多 → 检索评估** to run retrieval tests.

### How the reading guide works

- The first reading is a local, rule-based pass over the file. It selects common everyday clauses, keeps their text and page numbers, and separates practical suggestions from quoted obligations. It can miss unusual wording, handwritten changes, tables, exceptions, or ambiguous roles. It does not determine legal rights or guarantee completeness.
- The optional explanation runs only on the local model. The server retrieves the selected passages by index. Validation checks a supporting quote, amounts, dates and some conditions. An unsupported response leaves the basic guide in place. These checks cannot prove every interpretation.
- When the source selection includes the file, questions about a point keep its quoted text among the sources. Follow-ups can use the previous question from that point. The file-only setting excludes references and web searches before ranking. It does not change the selected model provider. Choose the local model or excerpts to avoid sending passages to a cloud model. When a form is incomplete, check the original signed copy. A regional rule may depend on the type of landlord or other facts outside the file.

Files may be UTF-8 Markdown, plain text, text-based PDF or DOCX. The limits are 8 MB, 180,000 extracted characters, 720 passages and 120 PDF pages per file. DOCX extraction reads the main text and does not reproduce page layout.

### Reading photos and scans

On macOS 12 or later with Xcode Command Line Tools installed, the app can also read JPEG, PNG and HEIC/HEIF photos and up to 12 scanned pages per PDF. The first use compiles a small Swift helper in a private temporary directory. Apple Vision reads the image locally. Input bytes are passed over a pipe. Extracted text is stored in the workspace. Text recognition itself does not call a cloud provider.

Only pages with image content and no extracted text are candidates for PDF recognition. Mixed PDFs retain readable pages on systems without Vision. Completely scanned files on those systems require prior OCR. A page containing just a selectable footer can still be missing the main image text. Check amounts, dates, handwriting, signatures, boxes and tables against the original. The guide shows extracted text and page numbers, and highlights pages read by OCR.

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
- **Document checklists.** When multiple Chinese questions match reading topics, the app checks the selected file one topic at a time. The response exposes `method: document_review`, a short summary, the answer, next step and original excerpts for each topic. The UI marks this path as local and model-free. A follow-up can narrow the review to one of those topics. Requests for external rules or public searches use the normal retrieval flow.
- **Retrieval.** Chinese and English BM25, normalized dense vectors or reciprocal rank fusion with k=60. For small libraries, dense search uses exact NumPy similarity. Local Qwen3-Embedding-4B produces 2,560 dimensions. The offline worker caches vectors by model and text fingerprint. A follow-up heuristic can include the previous question from the same document, session, reading point and source scope. A file-only session stays file-only when a subsequent API request omits `document_only`. Send `document_only: false` to permit other sources again.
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
| GET /api/workspace | Document inventory, available models and local OCR availability |
| POST /api/upload | Multipart file, role document or reference |
| GET /api/documents/{id} | Page text, OCR page numbers, reading guide, scoped references and history |
| POST /api/documents/{id}/reading/{index}/explain | Optional local explanation of a zero-based reading point |
| PATCH /api/documents/{id} | Correct topic and scope, invalidate affected history |
| GET /api/knowledge | Search the catalog by q, topic, scope and mode |
| POST /api/query/stream | NDJSON events for scope, retrieval, online evidence and answer. Optional zero-based `point` anchors a follow-up. `document_only: true` restricts evidence to the file. `online: false` disables web search |
| POST /api/verify/{id} | Check a registered source, without accepting a user-provided URL |
| GET /api/metrics | Counts and mean latency of retained turns |

The [evaluation set](backend/app/evaluation/benchmark.py) has 16 bilingual questions, each with one target reference. Recall@3 counts questions where that item ranks in the top three. MRR@3 averages reciprocal ranks with zero for misses. These are small, in-domain regression tests. They do not measure answer accuracy. The experiment report under the sample documents contains fictional data unrelated to this benchmark.

## Local data and deployment

The server binds to loopback. It has no multi-user authentication. Keep it off the public Internet. Text, history, citations and search result snapshots are stored locally in `backend/data/workspace.sqlite3`. Deleting a file removes associated turns and clears the vector cache. Selecting a cloud model sends the question, applicable follow-up context and relevant passages to that provider. To work offline, use a local model or excerpts and disable **联网搜索**.

Version 4 uses a new SQLite workspace and requires a document ID in each query. Earlier v3 JSON files are untouched. Re-upload files to use them in the new workspace. The legacy agent API remains separate in `app.legacy` with additional dependencies and requires a configured embedding environment. Do not mix old MiniLM vectors and Qwen vectors in one index.

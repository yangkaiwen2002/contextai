"""ContextAI, a single-user document and evidence workspace."""

import json
import re
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv
from fastapi import FastAPI, Form, HTTPException, UploadFile
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .evaluation.benchmark import benchmark
from .library import examples, references
from .pipeline.embedder import get_embedder
from .retrieval.workspace import detect, search
from .services import workspace_db as db
from .services.answers import (
    allowed_sources,
    close_model,
    excludes_web,
    explain_clause,
    explicit_scope,
    generate,
    providers,
    retrieval_text,
)
from .services.comparison import compare
from .services.document_review import render_review, review_questions
from .services.documents import MAX_FILE, extract_with_info, ocr_available, passages
from .services.reading import build_reading
from .services.verification import verify
from .services.web import check, public_query

load_dotenv(Path(__file__).resolve().parents[1] / ".env")
SCOPES = {
    "lease": ["BJ", "CA"],
    "api": ["v1", "v2"],
    "handbook": ["HK", "BJ"],
    "travel": ["HK", "BJ"],
    "warranty": ["standard", "plus"],
    "general": [],
}
Mode = Literal["hybrid", "keyword", "vector"]


@asynccontextmanager
async def lifespan(app):
    for r in examples():
        doc = {**r, "sample": True, "pages": [r["text"]], "role": "document"}
        doc.pop("text")
        doc.update(detect(doc["pages"][0], doc["title"]))
        if doc["topic"] == "general":
            doc["reason"] = "根据当前文件的原文回答，不套用示例制度。"
        stored = db.get(doc["id"])
        if stored is None or (stored.get("sample") and stored != doc):
            db.put(doc)
    yield
    get_embedder().close()
    close_model()


app = FastAPI(title="ContextAI", version="4.2", lifespan=lifespan)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"])


@app.middleware("http")
async def same_origin(request, call_next):
    from fastapi.responses import JSONResponse

    origin = request.headers.get("origin")
    if (
        request.method not in ("GET", "HEAD")
        and origin
        and origin != "http://" + request.headers["host"]
    ):
        return JSONResponse(status_code=403, content={"detail": "请从本地应用发起请求。"})
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


def document(key):
    d = db.get(key)
    if not d:
        raise HTTPException(404, "文档不存在。")
    return d


def card(d):
    return {
        **{k: v for k, v in d.items() if k != "pages"},
        "chunks": len(passages(d)),
        "characters": sum(map(len, d["pages"])),
    }


def collection(doc=None):
    refs = references()
    custom = [r for d in db.documents() if d["role"] == "reference" for r in passages(d)]
    if not doc:
        return refs + custom

    def matches(row):
        return row["topic"] == doc["topic"] and (
            row["scope"] == "*"
            or row["scope"] == doc["scope"]
            and (doc["scope"] or doc["topic"] == "general")
        )

    # Fictional office/plan/API rules are never applied to arbitrary uploads.
    return [
        r
        for r in refs + custom
        if matches(r)
        and r.get("doc_id") != doc["id"]
        and (doc["sample"] or r["kind"] != "example")
        and (not doc["sample"] or r["kind"] != "personal")
    ]


@app.get("/health")
def health():
    docs = [d for d in db.documents() if not d["sample"]]
    return {
        "status": "healthy",
        "documents_indexed": len(docs),
        "total_chunks": sum(len(passages(d)) for d in docs),
    }


@app.get("/api/workspace")
def workspace():
    e = get_embedder()
    docs = [card(d) for d in db.documents()]
    return dict(
        documents=[d for d in docs if not d["sample"]] + [d for d in reversed(docs) if d["sample"]],
        providers=providers(),
        local_ocr=ocr_available(),
        embedding=dict(name=e.name, available=e.available, dimension=e.dimension),
        scopes=SCOPES,
        total=len(collection()),
    )


@app.get("/api/documents/{key}")
def view(key: str):
    d = document(key)
    return dict(
        **card(d),
        pages=d["pages"],
        passages=passages(d),
        references=collection(d),
        history=db.history(key),
        reading=build_reading(d) if d["role"] == "document" and d["topic"] != "api" else None,
    )


def reading_point(doc, index):
    if doc["role"] != "document":
        raise HTTPException(404, "请先选择要解读的文件。")
    points = build_reading(doc)["points"]
    if not 0 <= index < len(points):
        raise HTTPException(404, "找不到这条内容，请重新打开文件。")
    point = points[index]
    for q in point["quotes"]:
        if not 1 <= q["page"] <= len(doc["pages"]) or q["text"] not in doc["pages"][q["page"] - 1]:
            raise HTTPException(409, "无法在原文定位这条内容。")
    return point


@app.post("/api/documents/{key}/reading/{index}/explain")
def expand_reading(key: str, index: int):
    """Only re-read the evidence on disk. No free-form prompt or cloud fallback."""
    d = document(key)
    point = reading_point(d, index)
    text = "\n".join(q["text"] for q in point["quotes"])
    explanation = explain_clause(text, d["topic"], point["title"]) if text else None
    return {"explanation": explanation}


@app.post("/api/upload")
def upload(file: UploadFile, role: Literal["reference", "document"] = Form("document")):
    title = (file.filename or "").replace("\\", "/").split("/")[-1].strip()[-180:]
    pages, ocr_pages = extract_with_info(title, file.file.read(MAX_FILE + 1))
    doc = dict(
        id=db.new_id(),
        title=title,
        role=role,
        sample=False,
        pages=pages,
        ocr_pages=ocr_pages,
        questions=[],
        **detect("\n".join(pages), title),
    )
    if len(passages(doc)) > 720:
        raise HTTPException(413, "片段太多，请拆分文档。")
    db.put(doc)
    return {**card(doc), "filename": title, "chunks_created": len(passages(doc))}


class Route(BaseModel):
    topic: str
    scope: str = ""


@app.patch("/api/documents/{key}")
def correct(key: str, body: Route):
    d = document(key)
    if d["sample"]:
        raise HTTPException(400, "示例范围已固定，请上传自己的文件。")
    if body.topic not in SCOPES or body.scope not in ["", *SCOPES[body.topic]]:
        raise HTTPException(422, "文档类型和适用范围不匹配。")
    d.update(topic=body.topic, scope=body.scope, reason="已按你的选择更新适用范围。")
    db.put(d)
    db.clear_related(key)
    return card(d)


@app.delete("/api/documents/{key}")
def remove(key: str):
    d = document(key)
    if d["sample"]:
        raise HTTPException(400, "示例为只读文档。")
    db.delete(key)
    get_embedder().clear_cache()
    return {"deleted": True}


@app.delete("/api/documents/{key}/history")
def clear_history(key: str, session_id: str | None = None):
    db.clear(key, session_id)
    return {"cleared": True}


@app.get("/api/knowledge")
def knowledge(q: str = "", topic: str = "", scope: str = "", mode: Mode = "keyword"):
    rows = [
        r
        for r in collection()
        if (not topic or r["topic"] == topic) and (not scope or r["scope"] in [scope, "*"])
    ]
    if q.strip():
        rows = search(q[:300], rows, mode, get_embedder(), limit=100)
    return {"rows": rows}


@app.post("/api/verify/{key}")
def source_check(key: str, q: str = ""):
    row = next((r for r in references() if r["kind"] == "official" and r["id"] == key), None)
    if not row:
        raise HTTPException(404, "仅核对已登记的公开原始链接。")
    return verify(row, q[:300] or row["title"])


class Ask(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    doc_id: str
    query: str = Field(min_length=1, max_length=700)
    session_id: str = Field(default_factory=db.new_id, pattern="^[a-zA-Z0-9-]{1,64}$")
    provider: Literal["local", "openai", "claude", "extract"] = "local"
    mode: Mode = "hybrid"
    online: bool = True
    public_terms: str = Field(default="", max_length=100)
    top_k: int = Field(default=6, ge=2, le=10)
    point: int | None = Field(default=None, ge=0)
    document_only: bool = False


def follow_up(q):
    return bool(
        re.search(
            r"^(那|那么|如果|还要|需要|再|它|这项|还有|具体|为什么|what about|and |how about|what if)|\b(?:they|this|that|those|it)\b|呢[？?]?$",
            q,
            re.I,
        )
    )


def pipeline(req):
    start = time.perf_counter()
    d = document(req.doc_id)
    prior = db.history(req.doc_id, req.session_id)
    point = reading_point(d, req.point) if req.point is not None else None
    last = prior[-1] if prior else {}
    last_point = last.get("reading_point", {})
    same_context = (not point and not last_point) or (
        point and last_point.get("key") == point["key"]
    )
    previous = last["question"] if last and same_context and follow_up(req.query) else ""
    # Apply source restrictions before any search, including progress events.
    requested = explicit_scope(req.query)
    # The browser submits the toggle on every turn, but API clients may omit it.
    # Never broaden a file-only session silently when that happens.
    file_only = req.document_only or (
        "document_only" not in req.model_fields_set
        and last.get("source_scope") in ("document", "conflict")
    )
    scope = "document" if file_only else requested
    online = req.online and scope not in ("knowledge", "document") and not excludes_web(req.query)
    if requested and scope != requested:
        scope = "conflict"
    if last.get("source_scope", "all") != (scope or "all"):
        previous = ""
    # Multi-part checklists are resolved from the located clauses as a unit.
    # This avoids losing later questions to top-k truncation or a model timeout.
    if scope in (None, "document") and not req.public_terms:
        review = review_questions(d, req.query, last.get("review_items", []) if previous else [])
        if review:
            sources = review["sources"]
            elapsed = round((time.perf_counter() - start) * 1000)
            web = dict(status="off", results=[], query="", note="本次按文件逐项核对，未搜索网页。")
            counts = dict(doc_count=len(sources), ref_count=0, search_query=req.query)
            yield dict(event="scope", reason=d["reason"], **counts)
            yield dict(
                event="retrieved",
                method="document_review",
                sources=sources,
                public_query="",
                retrieval_ms=elapsed,
            )
            yield dict(event="evidence", method="document_review", sources=sources, web=web)
            claims = [
                dict(text=item["answer"], source=item["sources"][0], sources=item["sources"])
                for item in review["review_items"]
                if item["sources"]
            ]
            result = dict(
                event="answer",
                method="document_review",
                session_id=req.session_id,
                question=req.query,
                source_scope=scope or "all",
                answer=render_review(review),
                claims=claims,
                comparisons=[],
                web=web,
                provider=req.provider,
                mode=req.mode,
                call=None,
                status="answered",
                latency_ms=elapsed,
                retrieval_ms=elapsed,
                **counts,
                **review,
            )
            db.save_turn(req.doc_id, req.session_id, result)
            yield result
            return
    # The latest question comes first. History never broadens the selected document or scope.
    question = retrieval_text(req.query)
    query = question + (" " + retrieval_text(previous)[:160] if previous else "")
    if point and point["title"] not in query:
        query += " " + point["title"]
    docs = passages(d) if scope in (None, "document") else []
    refs = collection(d) if scope in (None, "knowledge") else []
    yield dict(
        event="scope",
        reason=d["reason"],
        doc_count=len(docs),
        ref_count=len(refs),
        search_query=query,
    )
    search_start = time.perf_counter()
    ranked = search(query, docs + refs, req.mode, get_embedder(), limit=req.top_k + 5)
    if re.search(
        r"概括|摘要|总结|主要内容|留意什么|summari[sz]e|overview|这份文件(?:主要)?(?:讲|说|写|介绍)(?:了|的是)?什么",
        question,
        re.I,
    ):
        for r in docs[:3]:
            if not any(h["id"] == r["id"] for h in ranked):
                ranked.append(r)
    own = [r for r in ranked if r["kind"] == "document"]
    extra = [r for r in ranked if r["kind"] != "document"]
    # When a reader asks about a card, keep that exact passage even if another
    # clause uses similar words. The passage never becomes the public search query.
    selected = []
    if point and scope in (None, "document"):
        for i, quote in enumerate(point["quotes"][:3]):
            selected.append(
                dict(
                    kind="document",
                    title=d["title"],
                    page=quote["page"],
                    id=f"{d['id']}.reading.{req.point}.{i}",
                    doc_id=d["id"],
                    text=quote["text"],
                    topic=d["topic"],
                    scope=d["scope"],
                    source=(
                        f"第 {quote['page']} 页 · " if d["title"].lower().endswith(".pdf") else ""
                    )
                    + point["title"],
                )
            )
    selected.extend(extra[:1] if selected else own[:1] + extra[:1])
    # Reserve space for a reference even if the selected document dominates BM25.
    selected.extend(r for r in ranked if r not in selected)
    hits = selected[: max(req.top_k, len(point["quotes"]) + 1 if point else 0)]
    if d["topic"] == "lease" and own and re.search(r"押金|按金|deposit", query, re.I):
        header = next(
            (
                r
                for r in docs
                if re.search(r"出租人|出租方|房屋坐落|premises:|owner:", r["text"], re.I)
            ),
            None,
        )
        if header and all(r["id"] != header["id"] for r in hits):
            hits.append(header)
    retrieval_ms = round((time.perf_counter() - search_start) * 1000)
    words = (req.public_terms or public_query(d, query)) if online else ""
    yield dict(event="retrieved", sources=hits, public_query=words, retrieval_ms=retrieval_ms)
    if online:
        web, addition = check(d, words, req.query, hits)
        hits.extend(addition)
    else:
        web = dict(status="off", results=[], query="")
    if requested:
        hits = allowed_sources(req.query, hits)
    yield dict(event="evidence", web=web, sources=hits)
    claims, call = generate(req.provider, req.query, previous, hits) if hits else ([], None)
    answer = "\n".join(f"{c['text']} [{c['source']}]" for c in claims)
    if not claims:
        answer = (
            "I could not find enough supporting evidence in the selected sources."
            if re.search("[a-zA-Z]", req.query) and not re.search("[一-鿿]", req.query)
            else "没有找到足够依据。请核对文档范围、换个关键词，或补充相关资料。"
        )
        if scope == "document" and re.search("[一-鿿]", req.query):
            answer = (
                "这份文件里没有找到能确定答案的内容。请核对签字版和补充条款，或把相关页面一起上传。"
                if d["topic"] == "lease"
                else "这份文件里没有找到能回答这一问的内容。请核对原件，或上传写有相关说明的页面。"
            )
        if scope == "conflict":
            answer = "您选了只看文件，但问题要求查其他资料。请更改资料范围后再问。"
    result = dict(
        event="answer",
        source_scope=scope or "all",
        session_id=req.session_id,
        question=req.query,
        search_query=query,
        answer=answer,
        claims=claims,
        comparisons=[] if scope else compare(req.query, hits),
        status=("excerpt" if req.provider == "extract" else "answered")
        if claims
        else "insufficient",
        sources=hits,
        web=web,
        provider=req.provider,
        mode=req.mode,
        call=call,
        doc_count=len(docs),
        ref_count=len(refs),
        latency_ms=round((time.perf_counter() - start) * 1000),
        retrieval_ms=retrieval_ms,
    )
    # Separate the reading that prompted this question from the generated reply.
    if point:
        result["reading_point"] = dict(index=req.point, key=point["key"], title=point["title"])
    db.save_turn(req.doc_id, req.session_id, result)
    yield result


@app.post("/api/query")
def query(req: Ask):
    try:
        return list(pipeline(req))[-1]
    except RuntimeError as e:
        raise HTTPException(503, str(e))


@app.post("/api/query/stream")
def stream(req: Ask):
    d = document(req.doc_id)
    if req.point is not None:
        reading_point(d, req.point)

    def events():
        try:
            for event in pipeline(req):
                yield json.dumps(event, ensure_ascii=False) + "\n"
        except RuntimeError as e:
            yield json.dumps({"event": "error", "detail": str(e)}) + "\n"
        except Exception:
            yield (
                json.dumps(
                    {"event": "error", "detail": "检索服务暂时不可用，请切换关键词模式或稍后重试。"}
                )
                + "\n"
            )

    return StreamingResponse(events(), media_type="application/x-ndjson")


@app.get("/api/metrics")
def metrics():
    return db.metrics()


@app.post("/api/evaluation")
def evaluation(mode: Mode = "keyword"):
    return benchmark(mode)


@app.exception_handler(RuntimeError)
async def on_runtime_error(request, exc):
    from fastapi.responses import JSONResponse

    return JSONResponse(status_code=503, content={"detail": str(exc)})


app.mount(
    "/",
    StaticFiles(directory=Path(__file__).resolve().parents[2] / "frontend", html=True),
    name="workspace",
)

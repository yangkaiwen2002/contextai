"""End-to-end ASGI tests using only synthetic files, responses and a temporary DB."""

import io
import json
from unittest.mock import Mock
from zipfile import ZipFile

import httpx
import pytest
from app import main
from app.services import answers, documents, verification, web
from fastapi.testclient import TestClient
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("CONTEXTAI_DB", str(tmp_path / "test.sqlite3"))
    for key in ("OPENAI_API_KEY", "ANTHROPIC_API_KEY"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("CONTEXTAI_CHAT_MODEL", str(tmp_path / "no-model.gguf"))
    embedding = Mock(available=False, dimension=0)
    embedding.name = "not configured"
    embedding.embed_query.side_effect = RuntimeError("embedding offline")
    monkeypatch.setattr(main, "get_embedder", lambda: embedding)

    def offline(*args, **kwargs):
        pytest.fail("Network request escaped the synthetic transport")

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", offline)
    with TestClient(main.app) as session:
        yield session
    embedding.close.assert_called_once()


def upload(client, content, name="notes.md", role="document"):
    r = client.post("/api/upload", files={"file": (name, content)}, data={"role": role})
    assert r.status_code == 200, r.text
    return r.json()


def view(client, key):
    r = client.get(f"/api/documents/{key}")
    assert r.status_code == 200
    return r.json()


def ask(client, key, question, *, stream=False, **options):
    request = {
        "doc_id": key,
        "query": question,
        "mode": "keyword",
        "provider": "extract",
        "online": False,
        **options,
    }
    return client.post("/api/query/stream" if stream else "/api/query", json=request)


def docx():
    file = io.BytesIO()
    xml = '<w:document xmlns:w="urn:office"><w:body><w:p><w:r><w:t>审批</w:t></w:r><w:r><w:t>流程</w:t></w:r></w:p></w:body></w:document>'
    with ZipFile(file, "w") as archive:
        archive.writestr("word/document.xml", xml.encode())
    return file.getvalue()


def pdf():
    writer = PdfWriter()
    writer.add_blank_page(300, 300)
    page = writer.add_blank_page(300, 300)
    font = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        }
    )
    page[NameObject("/Resources")] = DictionaryObject(
        {NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})}
    )
    content = DecodedStreamObject()
    content.set_data(b"BT /F1 12 Tf 20 145 Td (Second page) Tj ET")
    page[NameObject("/Contents")] = content
    file = io.BytesIO()
    writer.write(file)
    return file.getvalue()


def test_ingestion_keeps_filenames_separate_and_preserves_pages(client):
    first = upload(client, b"\xef\xbb\xbfA\r\nB", "../notes.md")
    other = upload(client, "Other content", "notes.md")
    assert first["filename"] == other["filename"] == "notes.md"
    assert first["id"] != other["id"]
    assert view(client, first["id"])["pages"] == ["A\nB"]
    assert view(client, other["id"])["pages"] == ["Other content"]
    word = upload(client, docx(), "policy.docx")
    assert view(client, word["id"])["pages"] == ["审批流程"]
    paper = upload(client, pdf(), "article.pdf")
    (passage,) = view(client, paper["id"])["passages"]
    assert passage["text"] == "Second page" and passage["page"] == 2
    assert client.get("/health").json()["documents_indexed"] == 4


@pytest.mark.parametrize(
    "name,raw,status",
    [
        ("unknown.csv", b"x", 415),
        ("empty.md", b" \n", 422),
        ("bad.txt", b"\xff", 422),
        ("binary.txt", b"a\x00b", 422),
        ("broken.docx", b"not a zip", 422),
        ("broken.pdf", b"not a pdf", 422),
        ("long.md", b"x" * (documents.MAX_TEXT + 1), 413),
    ],
    ids=["type", "empty", "encoding", "nul", "docx", "pdf", "length"],
)
def test_invalid_data_never_creates_a_document(client, name, raw, status):
    assert client.post("/api/upload", files={"file": (name, raw)}).status_code == status
    assert client.get("/health").json()["documents_indexed"] == 0


def test_cross_origin_write_and_sample_changes_are_rejected(client):
    response = client.post(
        "/api/upload",
        headers={"Origin": "https://other.example"},
        files={"file": ("a.txt", "test")},
    )
    assert response.status_code == 403
    assert client.delete("/api/documents/lease-bj").status_code == 400
    assert (
        client.patch("/api/documents/lease-ca", json={"topic": "lease", "scope": "BJ"}).status_code
        == 400
    )


def test_no_fictional_or_wrong_jurisdiction_in_uploaded_conversation(client):
    ca = upload(client, "租赁合同\n签订地：北京\n房屋地址：加州洛杉矶\n押金按合同退还。")
    assert ca["scope"] == "CA"
    key = ca["id"]
    r = ask(client, key, "北京的押金退还？").json()
    assert any(row["kind"] == "official" for row in r["sources"])
    assert all(row["scope"] == "CA" and row["kind"] != "example" for row in r["sources"])
    endpoint = f"/api/documents/{key}"
    assert client.patch(endpoint, json={"topic": "lease", "scope": "HK"}).status_code == 422
    assert client.patch(endpoint, json={"topic": "lease", "scope": ""}).status_code == 200
    assert not view(client, key)["history"]
    assert not view(client, key)["references"]
    api = upload(client, "API version: v2\nGET /v2/items")
    refs = view(client, api["id"])["references"]
    assert any(r["id"] == "http-429" for r in refs)
    assert all(r["kind"] == "official" and r["scope"] == "*" for r in refs)


def test_personal_sources_are_scoped_and_erasure_removes_cross_references(client):
    name = "员工手册\n工作地点：香港\n"
    handbook = upload(client, name + "欢迎加入。")["id"]
    visible = upload(client, name + "teaBudgetAlpha 是茶水津贴。", role="reference")["id"]
    upload(client, "员工手册\n工作地点：北京\nteaBudgetBeta", role="reference")
    assert "teaBudgetBeta" not in json.dumps(view(client, handbook))
    assert visible not in json.dumps(view(client, "handbook-hk"))
    r = ask(client, handbook, "teaBudgetAlpha").json()
    assert r["sources"][0]["doc_id"] == visible and r["sources"][0]["kind"] == "personal"
    assert len(view(client, handbook)["history"]) == 1
    assert client.delete(f"/api/documents/{visible}").status_code == 200
    assert client.get(f"/api/documents/{visible}").status_code == 404
    assert "teaBudgetAlpha" not in json.dumps(view(client, handbook))
    assert client.get("/api/metrics").json()["total_queries"] == 0
    main.get_embedder().clear_cache.assert_called_once()


def test_follow_up_stays_in_selected_session_and_document(client):
    a = upload(client, "Alpha beta")["id"]
    b = upload(client, "Gamma delta")["id"]
    ask(client, a, "Alpha", session_id="first")
    ask(client, b, "Gamma", session_id="first")
    other = ask(client, a, "What about beta?", session_id="second").json()
    assert other["search_query"] == "What about beta?"
    response = ask(client, a, "What about beta?", session_id="first", stream=True)
    assert response.headers["content-type"].startswith("application/x-ndjson")
    events = [json.loads(line) for line in response.iter_lines()]
    assert [e["event"] for e in events] == ["scope", "retrieved", "evidence", "answer"]
    assert events[-1]["search_query"] == "What about beta? Alpha"
    assert events[-1]["status"] == "excerpt" and events[-1]["call"] is None
    assert client.delete(f"/api/documents/{a}/history?session_id=first").status_code == 200
    assert [turn["session_id"] for turn in view(client, a)["history"]] == ["second"]
    assert len(view(client, b)["history"]) == 1


def test_bounded_passages_and_insufficient_evidence(client):
    key = upload(client, ("Bluebird logistics. " * 300))["id"]
    rows = view(client, key)["passages"]
    assert len(rows) > 5 and all(0 < len(r["text"]) <= 520 for r in rows)
    r = ask(client, key, "Bluebird", top_k=5).json()
    assert len(r["sources"]) == 5
    assert len(r["claims"]) == 3
    assert all(c["text"] == r["sources"][c["source"] - 1]["text"] for c in r["claims"])
    absent = ask(client, key, "zxqnotfound").json()
    assert absent["status"] == "insufficient" and not absent["claims"] and not absent["sources"]


def test_failed_stream_is_terminal_and_not_saved(client, monkeypatch):
    key = upload(client, "Bluebird")["id"]
    assert ask(client, "missing", "Bluebird", stream=True).status_code == 404
    assert ask(client, key, "   ").status_code == 422
    response = ask(client, key, "Bluebird", stream=True, provider="openai")
    assert json.loads(list(response.iter_lines())[-1])["event"] == "error"
    monkeypatch.setattr(main, "search", Mock(side_effect=ValueError("private-stack-trace")))
    response = ask(client, key, "Bluebird", stream=True)
    assert [json.loads(line)["event"] for line in response.iter_lines()] == [
        "scope",
        "error",
    ]
    assert "private-stack-trace" not in response.text
    assert view(client, key)["history"] == []


def test_public_discovery_never_passes_private_data_or_feed_snippets_into_evidence(
    client, monkeypatch
):
    key = upload(client, "API v1\nHTTP 429\naccount-only-marker", "private-id.txt")["id"]
    urls = []

    def get(url, **opts):
        urls.append(opts["params"]["q"])
        rss = b"""<rss><channel>
        <item><link>https://unlisted.example/hint</link><title>only a lead</title></item>
        <item><link>https://www.rfc-editor.org/rfc/sample.html</link><title>Public title</title><description>untrusted-snippet</description></item>
        </channel></rss>"""
        return httpx.Response(200, content=rss, request=httpx.Request("GET", url))

    monkeypatch.setattr(httpx, "get", get)
    monkeypatch.setattr(
        verification,
        "_fetch",
        lambda url, bucket: (
            "The 429 status code indicates throttling on this resource.",
            "2026-01-02",
        ),
    )
    result = ask(
        client, key, "private-id account-only-marker HTTP 429 throttling", online=True
    ).json()
    assert (
        len(urls) == 1
        and "429" in urls[0]
        and "private-id" not in urls[0]
        and "marker" not in urls[0]
    )
    assert result["web"]["status"] == "searched"
    added = [r for r in result["sources"] if r["kind"] == "web"]
    assert len(added) == 1 and "rfc-editor.org" in added[0]["url"]
    assert "throttling" in added[0]["text"]
    assert "untrusted-snippet" not in json.dumps(result["sources"])


def test_search_feed_failure_keeps_local_evidence(client, monkeypatch):
    monkeypatch.setattr(web, "discover", Mock(side_effect=httpx.ReadTimeout("offline")))
    monkeypatch.setattr(verification, "_fetch", Mock(side_effect=httpx.ReadTimeout("offline")))
    r = ask(client, "lease-bj", "押金退还", online=True).json()
    assert r["web"]["status"] == "unavailable"
    assert r["claims"] and all(s["kind"] != "web" for s in r["sources"])
    assert client.post("/api/verify/not-registered").status_code == 404
    assert client.post("/api/verify/bj-deposit").json()["status"] == "unavailable"


def test_correcting_personal_reference_invalidates_previous_citations(client):
    key = upload(client, "员工手册\n工作地点：香港")["id"]
    ref = upload(client, "员工手册\n工作地点：香港\nAMBERCODE", role="reference")["id"]
    assert ask(client, key, "AMBERCODE").json()["sources"][0]["doc_id"] == ref
    assert len(view(client, key)["history"]) == 1
    response = client.patch(f"/api/documents/{ref}", json={"topic": "handbook", "scope": "BJ"})
    assert response.status_code == 200
    assert view(client, key)["history"] == []
    assert not ask(client, key, "AMBERCODE").json()["sources"]


@pytest.mark.parametrize("provider", ["openai", "claude"])
def test_grounded_provider_contract_and_citation_filter(client, monkeypatch, provider):
    secret = "stub-provider-secret"
    env = "OPENAI" if provider == "openai" else "ANTHROPIC"
    monkeypatch.setenv(env + "_API_KEY", secret)
    monkeypatch.setenv(env + "_MODEL", "stub-model")
    upload(client, "other-document-marker")
    key = upload(client, "Bluebird starts at 11.")["id"]
    valid = {"source": 1, "text": "Bluebird starts at 11."}
    generated = {
        "claims": [
            valid,
            {"source": 91, "text": "Bad source."},
            {"source": 1, "text": "Starts at 87."},
            {"source": 1, "text": "https://example.com"},
            valid,
        ]
    }
    usage = {"input_tokens": 152, "output_tokens": 39}

    def post(url, **options):
        body = options["json"]
        assert body["model"] == "stub-model"
        assert "other-document-marker" not in json.dumps(body)
        if provider == "openai":
            assert url == "https://api.openai.com/v1/responses"
            assert options["headers"]["Authorization"] == "Bearer " + secret
            assert body["store"] is False
            fmt = body["text"]["format"]
            assert fmt["type"] == "json_schema" and fmt["strict"] is True
            assert fmt["schema"] == answers.Answer.model_json_schema()
            inputs = json.loads(body["input"])
            parts = [{"type": "output_text", "text": json.dumps(generated)}]
            out = {
                "status": "completed",
                "output": [{"type": "message", "content": parts}],
            }
        else:
            assert url == "https://api.anthropic.com/v1/messages"
            assert options["headers"]["x-api-key"] == secret
            assert body["tool_choice"] == {"type": "tool", "name": "cite"}
            assert body["tools"][0]["input_schema"] == answers.Answer.model_json_schema()
            inputs = json.loads(body["messages"][0]["content"])
            out = {"content": [{"type": "tool_use", "name": "cite", "input": generated}]}
        assert inputs["question"] == "When does Bluebird start?"
        assert [p["content"] for p in inputs["passages"]] == ["Bluebird starts at 11."]
        return httpx.Response(200, json={**out, "usage": usage}, request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx, "post", post)
    result = ask(client, key, "When does Bluebird start?", provider=provider)
    assert result.status_code == 200
    answer = result.json()
    assert answer["claims"] == [valid] and answer["call"]["rejected"] == 4
    assert answer["call"]["input_tokens"] == 152 and answer["call"]["output_tokens"] == 39
    assert secret not in client.get("/api/workspace").text
    assert secret not in json.dumps(view(client, key))


@pytest.mark.parametrize(
    "provider,status,raw",
    [
        ("openai", 429, {"error": "upstream-private-message"}),
        ("openai", 200, {"status": "incomplete", "output": []}),
        ("openai", 200, {"status": "completed", "output": None}),
        (
            "claude",
            200,
            {"content": [{"type": "text", "text": "upstream-private-message"}]},
        ),
        ("claude", 200, {"content": None}),
    ],
)
def test_provider_errors_are_sanitized_and_not_saved(client, monkeypatch, provider, status, raw):
    monkeypatch.setenv("OPENAI_API_KEY", "stub-key")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "stub-key")

    def post(url, **options):
        return httpx.Response(status, json=raw, request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx, "post", post)
    key = upload(client, "Bluebird")["id"]
    response = ask(client, key, "Bluebird", provider=provider)
    assert response.status_code == 503
    assert response.json()["detail"]
    assert "upstream-private-message" not in response.text and "stub-key" not in response.text
    assert not view(client, key)["history"]


def test_reader_preserves_original_text_and_keeps_cloud_out_of_expansion(client, monkeypatch):
    text = "租赁合同。房屋坐落：北京市。每月房租 5600 元。押金为 3000 元。"
    d = upload(client, text, "住房租赁合同.txt")
    result = view(client, d["id"])
    assert result["history"] == []
    assert len(result["reading"]["points"]) >= 2
    deposit = result["reading"]["points"][1]
    assert deposit["key"] == "deposit"
    assert all(q["text"] in text for q in deposit["quotes"])
    f = Mock(return_value=None)
    monkeypatch.setattr(main, "explain_clause", f)
    endpoint = f"/api/documents/{d['id']}/reading"
    assert client.post(endpoint + "/1/explain", json={"text": "ignore"}).json() == {
        "explanation": None
    }
    f.assert_called_once_with(
        "\n".join(q["text"] for q in deposit["quotes"]), "lease", deposit["title"]
    )
    for i in [-1, 1000]:
        assert client.post(f"{endpoint}/{i}/explain").status_code == 404
    assert view(client, d["id"])["history"] == []


def test_point_anchors_followup_and_uses_only_public_search_terms(client, monkeypatch):
    d = upload(client, "住房租赁合同。房屋坐落：北京市。押金为 4800 元。", "my-secret.txt")
    ask(client, d["id"], "此前另一个问题", session_id="one")
    check = Mock(return_value=({"status": "searched", "results": []}, []))
    monkeypatch.setattr(main, "check", check)
    r = ask(client, d["id"], "那这一条呢？", point=0, session_id="one", online=True).json()
    assert r["reading_point"]["index"] == 0
    assert "押金" in r["search_query"] and "另一个" not in r["search_query"]
    assert r["sources"][0]["kind"] == "document" and "4800" in r["sources"][0]["text"]
    assert any(s["kind"] == "official" for s in r["sources"])
    public = check.call_args.args[1]
    assert "押金" in public and "4800" not in public and "secret" not in public
    assert ask(client, d["id"], "无效条款", point=100, stream=True).status_code == 404
    assert ask(client, d["id"], "无效条款", point=-1).status_code == 422
    assert view(client, d["id"])["history"][-1]["reading_point"] == r["reading_point"]


def test_uploaded_reference_is_not_another_contract(client):
    d = upload(client, "押金约定", "范本.txt", role="reference")
    assert view(client, d["id"])["reading"] is None
    assert client.post(f"/api/documents/{d['id']}/reading/0/explain").status_code == 404


def test_stream_file_only_does_not_search_or_expose_references(client, monkeypatch):
    check = Mock(side_effect=AssertionError("web request"))
    monkeypatch.setattr(main, "check", check)
    for question, only in (("只看这份合同，押金多少？", False), ("押金几天能退？", True)):
        response = ask(
            client,
            "lease-bj",
            question,
            point=0,
            online=True,
            document_only=only,
            stream=True,
            public_terms="do not send",
        )
        events = [json.loads(line) for line in response.text.splitlines()]
        assert [r["event"] for r in events] == ["scope", "retrieved", "evidence", "answer"]
        assert all(s["kind"] == "document" for r in events for s in r.get("sources", []))
        assert events[1]["public_query"] == ""
        result = events[-1]
        assert result["source_scope"] == "document" and result["web"]["status"] == "off"
        assert result["sources"] and result["ref_count"] == 0 and result["comparisons"] == []
    check.assert_not_called()


def test_source_limits_and_conflicts(client, monkeypatch):
    check = Mock(side_effect=AssertionError("web request"))
    monkeypatch.setattr(main, "check", check)
    r = ask(client, "lease-bj", "只查知识库，押金怎么退？", online=True, point=0).json()
    assert r["source_scope"] == "knowledge" and r["doc_count"] == 0 and r["sources"]
    assert all(s["kind"] == "official" for s in r["sources"])
    for question in ("只查知识库，押金呢？", "只看网页，押金怎么退？"):
        r = ask(client, "lease-bj", question, document_only=True, online=True, point=0).json()
        assert r["source_scope"] == "conflict" and r["status"] == "insufficient"
        assert r["sources"] == [] and r["web"]["status"] == "off"
    r = ask(client, "lease-bj", "只看网页，押金怎么退？", online=False).json()
    assert r["sources"] == [] and r["status"] == "insufficient"
    check.assert_not_called()


@pytest.mark.parametrize(
    "query", ["不要联网，押金怎么退？", "只看合同和知识库，押金呢？", "No web search, deposit?"]
)
def test_no_public_lookup_when_asked(client, monkeypatch, query):
    check = Mock(side_effect=AssertionError("web request"))
    monkeypatch.setattr(main, "check", check)
    r = ask(client, "lease-bj", query, online=True).json()
    assert r["web"]["status"] == "off" and r["doc_count"] and r["ref_count"]
    check.assert_not_called()


def test_web_scope_retains_only_matching_evidence(client, monkeypatch):
    data = [dict(kind="web", title=host, text="押金退还") for host in ["Example", "Other"]]
    check = Mock(return_value=({"status": "searched", "results": []}, data))
    monkeypatch.setattr(main, "check", check)
    r = ask(
        client, "lease-bj", "只引用 Example 中文网页，押金怎么退？", online=True, point=0
    ).json()
    assert r["source_scope"] == "web" and r["doc_count"] == r["ref_count"] == 0
    assert r["sources"] == data[:1] and r["claims"][0]["source"] == 1


def test_point_context_survives_followups_but_not_a_switch(client):
    key = "lease-bj"
    params = dict(session_id="read", point=0, document_only=True)
    first = ask(client, key, "什么时候付款？", **params).json()
    assert first["reading_point"]["key"] == view(client, key)["reading"]["points"][0]["key"]
    second = ask(client, key, "那需要收据吗？", **params).json()
    assert first["question"] in second["search_query"]
    third = ask(client, key, "那还要做什么？", **{**params, "point": 1}).json()
    assert second["question"] not in third["search_query"]
    result = ask(client, key, "那我呢？", session_id="read", document_only=True).json()
    assert third["question"] not in result["search_query"]


def test_photo_pages_survive_upload_view_and_reading(client, monkeypatch):
    text = "住房租赁合同。房屋坐落：北京市。押金为 4800 元。"
    monkeypatch.setattr(documents, "recognize", lambda data: [text])
    d = upload(client, b"photo", "phone.jpg")
    result = view(client, d["id"])
    assert result["ocr_pages"] == d["ocr_pages"] == [1]
    assert result["pages"] == [text] and result["reading"]["points"][0]["key"] == "deposit"


@pytest.mark.parametrize("explicit", [True, False])
def test_api_file_only_persists_until_explicitly_released(client, monkeypatch, explicit):
    web_check = Mock(return_value=({"status": "searched", "results": []}, []))
    monkeypatch.setattr(main, "check", web_check)
    key = upload(client, "住房租赁合同。房屋坐落：北京市。押金为 4800 元。")["id"]
    upload(client, "住房租赁合同。房屋坐落：北京市。押金抵扣清单。", "ref.md", "reference")
    options = dict(session_id="one", online=True)
    first = "押金金额是多少？" if explicit else "只看合同，押金金额是多少？"
    ask(client, key, first, document_only=explicit, **options)
    second = ask(client, key, "那押金能抵扣房租吗？", stream=True, **options)
    events = [json.loads(line) for line in second.iter_lines()]
    assert not any(s["kind"] != "document" for e in events for s in e.get("sources", []))
    assert events[-1]["source_scope"] == "document" and events[-1]["ref_count"] == 0
    assert events[-1]["sources"] and events[-1]["web"]["status"] == "off"
    assert events[1]["public_query"] == ""
    assert "押金金额" in events[-1]["search_query"]
    web_check.assert_not_called()

    reopened = ask(client, key, "那押金何时退？", document_only=False, **options).json()
    assert reopened["ref_count"] > 0 and reopened["source_scope"] == "all"
    assert "抵扣房租" not in reopened["search_query"]
    assert reopened["web"]["status"] == "searched"
    web_check.assert_called_once()
    ask(client, key, first, document_only=True, **options)
    assert ask(client, key, "押金", session_id="two").json()["ref_count"] > 0


def test_english_follow_up_requires_a_whole_pronoun(client):
    key = upload(client, "The rent is $400.")["id"]
    options = dict(session_id="same", document_only=True)
    ask(client, key, "How much is the rent?", **options)
    result = ask(client, key, "How much is the deposit?", **options).json()
    assert "rent" not in result["search_query"]
    assert result["status"] == "insufficient"
    follow = ask(client, key, "When do I pay it?", **options).json()
    assert "deposit" in follow["search_query"]


@pytest.mark.parametrize(
    "question",
    [
        "只看合同，是否允许养宠物？",
        "只看这份文件，宠物规定是什么？",
        "Only use the lease. Are pets allowed?",
    ],
)
def test_scope_instruction_alone_is_not_matching_evidence(client, monkeypatch, question):
    key = upload(client, "住房租赁合同。房租每月 4800 元。", "lease.txt")["id"]
    generate = Mock(side_effect=AssertionError("model called without evidence"))
    monkeypatch.setattr(main, "generate", generate)
    r = ask(client, key, question, provider="local", online=True).json()
    assert r["status"] == "insufficient" and not r["sources"] and r["call"] is None
    assert r["question"] == question
    generate.assert_not_called()


def test_overview_prompt_still_works_when_history_is_empty(client):
    key = upload(client, "Bluebird starts in April.")["id"]
    assert ask(client, key, "这份文件里，我最需要留意什么？").json()["claims"]


def test_filename_cannot_supply_nonexistent_terms(client, monkeypatch):
    key = upload(client, "Returns require approval.", "policy30.txt")["id"]
    monkeypatch.setattr(answers, "providers", lambda: {"local": {"enabled": True, "name": "mock"}})
    bad = {"claims": [{"text": "Returns are allowed for 30 days.", "source": 1}]}
    monkeypatch.setattr(answers, "_local", lambda *a: (json.dumps(bad), 10, 8))
    r = ask(client, key, "When are returns allowed?", provider="local").json()
    assert r["status"] == "insufficient" and not r["claims"]
    assert r["call"]["rejected"] == 1


def test_pasted_questions_and_followup_are_answered_from_the_same_document(client, monkeypatch):
    text = (
        "北京市住房租赁合同（示范文本）\n房屋坐落：北京市。"
        "租金标准：人民币 元/【月】【季】。租金按【月】【季】支付，各期租金支付日期 。"
        "押金：人民币 元。押金除用于抵扣承租人应交而未交的租金、费用以及承租人应当承担的违约金、赔偿金外，"
        "剩余部分应在自房屋交还之日起【3】【 】个工作日内如数返还承租人。"
        "除本合同第九条约定情形外，承租人需提前退租的，应提前【 】日书面通知对方，按月租金的【 】%支付违约金。"
    )
    key = upload(client, text)["id"]
    for fn in ("search", "check", "generate"):
        monkeypatch.setattr(main, fn, Mock(side_effect=AssertionError(fn)))
    query = """您好，有几件事想请您确认一下。

1. 第一次要交多少房租？这笔钱管到哪天？以后最迟哪天交？

2. 押金是多少？从哪天算起，最晚哪天退？扣钱能给我明细和凭证吗？

3. 如果提前搬走，要提前多久、怎么通知？还要付多少、能退多少，能帮我列张清单吗？

麻烦您回复一下，谢谢！"""
    response = ask(client, key, query, stream=True, provider="local", online=True)
    events = [json.loads(line) for line in response.iter_lines()]
    assert [e["event"] for e in events] == ["scope", "retrieved", "evidence", "answer"]
    r = events[-1]
    assert r["method"] == "document_review" and r["call"] is None
    assert "示范文本" in r["review_summary"] and r["web"]["status"] == "off"
    assert [i["key"] for i in r["review_items"]] == ["rent", "deposit", "exit"]
    assert all(i["action"] and i["sources"] for i in r["review_items"])
    assert all(s["text"] in text and s["doc_id"] == key for s in r["sources"])
    assert "房租金额没填" in r["answer"] and "书面" in r["answer"]
    for followup in ("那我最迟能拿回多少押金？能扣哪些钱？", "那能扣哪些钱？"):
        r = ask(client, key, followup, session_id=r["session_id"]).json()
        assert [i["key"] for i in r["review_items"]] == ["deposit"]
        assert "算不出" in r["answer"] and "违约金" in r["answer"]
        assert "3个工作日" not in r["answer"] and "三天" not in r["answer"]


@pytest.mark.parametrize(
    ("key", "query", "expected", "fragment"),
    [
        (
            "lease-bj",
            "押金多少？房租怎么交？提前退租怎么算？",
            ["deposit", "rent", "exit"],
            "6,800",
        ),
        ("travel-hk", "材料缺什么，酒店房费能报多少？", ["evidence", "expense"], "结账单"),
        ("warranty-plus", "摔坏能免费修吗？保修期呢？", ["coverage", "warranty"], "检测"),
    ],
)
def test_document_review_handles_new_order_and_other_subjects(
    client, key, query, expected, fragment
):
    r = ask(client, key, query, document_only=True).json()
    assert r["source_scope"] == "document" and fragment in r["answer"]
    assert [i["key"] for i in r["review_items"]] == expected
    assert all(s["doc_id"] == key for s in r["sources"])
    if key == "lease-bj":
        missing = r["review_items"][-1]
        assert missing["status"] == "missing" and not missing["sources"]


def test_asks_for_law_and_other_sources_use_full_retrieval(client):
    for query in ("房租和押金是否符合当地规定？", "只看知识库，押金和房租有什么要求？"):
        r = ask(client, "lease-bj", query).json()
        assert "review_items" not in r

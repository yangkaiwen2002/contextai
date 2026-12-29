"""Scope selection and retrieval contracts, independent of model weights."""

import json
from pathlib import Path

import numpy as np
import pytest
from app.models.schemas import Chunk
from app.retrieval.bm25_retriever import BM25Retriever
from app.retrieval.workspace import detect, search


def test_all_examples_route_from_text_not_tags():
    assets = Path(__file__).resolve().parents[1] / "backend/knowledge"
    for row in json.loads((assets / "examples.json").read_text()):
        found = detect(row["text"])
        assert (found["topic"], found["scope"]) == (row["topic"], row["scope"]), row[
            "id"
        ]


@pytest.mark.parametrize(
    "body,topic,scope",
    [
        ("Please update the release schedule in Beijing.", "general", ""),
        ("租赁合同。甲方地址为北京，签约地点为加州。", "lease", ""),
        ("租赁合同。房屋坐落：北京市朝阳区，签约地：加州。", "lease", "BJ"),
        ("签署于北京。房屋租赁合同，房屋地址：加利福尼亚。", "lease", "CA"),
        ("租約。房屋位於加州。承租人為北京居民。", "lease", "CA"),
        ("住房租赁合同：房屋位于北京。房屋位于加州。", "lease", ""),
        ("Lease. Signed in Beijing. Premises: 42 Elm Ct, San Jose, CA", "lease", "CA"),
        ("Tenant in California; lease signed in Beijing.", "lease", ""),
        ("差旅报销\n费用归属办公室：香港\n出差地：北京", "travel", "HK"),
        ("员工手册\n工作地点：北京\n出差地：香港", "handbook", "BJ"),
        ("API version: 2.0\nMigration note for /v1/users", "api", "v2"),
        ("API version: v20", "api", ""),
        ("HTTP 429 Too Many Requests", "api", ""),
        ("GET /orders", "api", ""),
        ("POST /v1/orders", "api", "v1"),
        ("HTTP/1.1 404 Not Found", "api", ""),
        ("API docs", "api", ""),
        ("GET /users HTTP/2 201", "api", ""),
        ("API migration from /v1/users to /v2/users", "api", ""),
        ("Warranty plan: Plus", "warranty", "plus"),
    ],
)
def test_router(body, topic, scope):
    result = detect(body)
    assert (result["topic"], result["scope"]) == (topic, scope)
    assert result["reason"]


def test_explicit_address_blocks_filename_fallback():
    assert detect("房屋坐落：天津市", "北京住房租赁合同.md")["scope"] == ""


@pytest.mark.parametrize(
    "query,text,hit",
    [
        ("按金什麼時候退還？", "押金退还期为七日。", "押金"),
        ("PTO days", "年假日数须核对员工手册。", "年假"),
        ("押金", "The deposit is due today.", "deposit"),
        ("需要什么材料？", "合同签字后附上申请凭证。", "凭证"),
        ("報銷", "发票报销", "报销"),
        ("api限流", "接口调用频率", "接口"),
        ("重试 429", "HTTP 429: retry later.", "retry"),
        ("租", "租金", "租"),
    ],
)
def test_positive_bm25_even_for_one_chunk(query, text, hit):
    row = {"id": "x", "text": text}
    [result] = search(query, [row], "keyword")
    assert hit in result["terms"]
    assert result["bm25"] > 0 and result["sparse_rank"] == 1
    assert result["dense_rank"] is None and result["rrf"] == 0
    assert "terms" not in row


def test_no_filler_or_unrelated_matches():
    for query in ("", "什么时候？", "再看一下", "水电费", "What is the"):
        assert not search(query, [{"text": "押金五日内退还"}], "keyword")


def test_no_silent_fallback():
    with pytest.raises(RuntimeError):
        search("query", [{"text": "query"}], "hybrid")
    with pytest.raises(ValueError):
        search("query", [{"text": "query"}], "typo")


class Encoder:
    def embed(self, texts):
        assert texts == ["押金", "退还押金需提交收据的原件", "查看学校课表"]
        return np.array([[0, 1], [0.6, 0.8], [1, 0]])

    def embed_query(self, text):
        return np.array([1, 0])


def test_rrf_uses_independent_ranks_and_only_fuses_at_the_end():
    rows = [
        {"id": i, "text": t}
        for i, t in enumerate(["押金", "退还押金需提交收据的原件", "查看学校课表"])
    ]
    [hit] = search("押金", rows, "hybrid", Encoder(), limit=1)
    assert hit["id"] == 1
    assert hit["dense_rank"] == hit["sparse_rank"] == 2
    assert hit["rrf"] == pytest.approx(2 / 62)
    assert hit["cosine"] == pytest.approx(0.6)
    assert [r["id"] for r in search("押金", rows, "keyword")] == [0, 1]
    assert [r["id"] for r in search("押金", rows, "vector", Encoder())] == [2, 1]


def test_legacy_bm25():
    retriever = BM25Retriever(
        [
            Chunk(
                chunk_id="id", source_file="test", text="押金", start_char=0, end_char=2
            )
        ]
    )
    assert retriever.search("deposit") == [("id", 1.0)]
    assert retriever.search("unrelated") == []

"""Integrity checks for local references and fictional example documents."""

from datetime import date
from urllib.parse import urlsplit

from app.library import examples, references
from app.retrieval.workspace import search


def test_consistent_provenance():
    rows = references()
    assert len(rows) >= 35
    assert len({r["id"] for r in rows}) == len(rows)
    for r in rows:
        assert 0 < len(r["text"]) < 450 and r["title"] and r["source"]
        assert r["keywords"] and all(isinstance(k, str) for k in r["keywords"])
        stamp = r["updated"]
        date.fromisoformat(stamp + "-01" if len(stamp) == 7 else stamp)
        if r["kind"] == "official":
            link = urlsplit(r["url"])
            assert link.scheme == "https" and link.hostname
        else:
            assert r["kind"] == "example" and not r["url"]
            assert "示例" in r["source"] and r["topic"] != "lease"
        if r["scope"] == "*":
            assert r["topic"] == "api" and r["kind"] == "official"


def test_every_example_has_a_distinct_reference_pool():
    catalog = references()
    docs = examples()
    assert len({doc["id"] for doc in docs}) == len(docs)
    assert len({doc["topic"] for doc in docs}) >= 5
    for doc in docs:
        assert doc["title"].endswith(".md") and len(doc["questions"]) == 3
        if doc["topic"] == "general":
            from app.retrieval.workspace import detect

            assert detect(doc["text"], doc["title"])["topic"] == "general"
            assert not any(r["topic"] == "general" for r in catalog)
            continue
        pool = [r for r in catalog if r["topic"] == doc["topic"] and r["scope"] == doc["scope"]]
        assert len(pool) >= 3
        for q in doc["questions"]:
            assert search(q, pool, "keyword"), (doc["id"], q)


def test_deposit_results_expose_different_rules():
    pool = [r for r in references() if r["topic"] == "lease"]
    for scope, expected in [("CA", "21 calendar days"), ("BJ", "3 个工作日")]:
        hits = search("退租后几天拿回押金？", [r for r in pool if r["scope"] == scope], "keyword")
        assert expected in hits[0]["text"]


def test_readers_cannot_mutate_catalog():
    references()[0]["keywords"].append("not-in-the-index")
    assert "not-in-the-index" not in references()[0]["keywords"]

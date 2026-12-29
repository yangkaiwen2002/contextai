"""Network-free tests of the source checker."""

from contextlib import contextmanager

import httpx
import pytest
from app.library import references
from app.services import verification as v

BJ = {r["id"]: r for r in references() if r["kind"] == "official"}
FACT = "住房租赁企业应当自承租人返还住房后三个工作日内向承租人退还剩余押金。"


@pytest.fixture
def page(monkeypatch):
    v._fetch.cache_clear()
    calls = []

    def install(body, status=200):
        @contextmanager
        def fake(method, url, **options):
            assert method == "GET" and not options["follow_redirects"] and not options["trust_env"]
            calls.append(url)
            yield httpx.Response(
                status,
                headers={"Content-Type": "text/html; charset=utf-8"},
                request=httpx.Request(method, url),
                content=body.encode(),
            )

        monkeypatch.setattr(httpx, "stream", fake)
        return calls

    yield install
    v._fetch.cache_clear()


def test_all_catalogued_official_sources_explicitly_allowed():
    for key, r in BJ.items():
        assert v.allowed(r["url"], r["topic"], r["scope"]), key


@pytest.mark.parametrize(
    "url",
    [
        "https://www.beijing.gov.cn.example.com/",
        "https://www.beijing.gov.cn@localhost/a",
        "https://x@www.beijing.gov.cn/",
        "http://www.beijing.gov.cn/",
        "https://www.beijing.gov.cn:8000/",
        "https://oag.ca.gov/tenants",
        "https://127.0.0.1/",
        "https://www.beijing.gov.cn\\@evil.example/",
        "file:///etc/hosts",
    ],
)
def test_denied_origins_never_fetched(page, url):
    calls = page(FACT)
    result = v.verify(dict(BJ["bj-deposit"], url=url), "押金")
    assert result["status"] == "blocked" and not calls


@pytest.mark.parametrize("status", [301, 403, 500])
def test_disallow_redirects_and_error_pages(page, status):
    calls = page(FACT, status)
    assert v.verify(BJ["bj-deposit"], "")["status"] == "unavailable"
    assert len(calls) == 1


def test_match_is_not_a_positive_status_code(page):
    wrong = FACT.replace("三个", "九个")
    page(f"<script>{FACT}</script><nav>{FACT}</nav><p>{wrong}</p>")
    result = v.verify(BJ["bj-deposit"], "押金")
    assert result["status"] == "unconfirmed" and result["excerpt"] == ""


def test_check_specific_passage_not_whole_source(page):
    calls = page(f"<p>{FACT}</p>")
    hit = v.verify(BJ["bj-deposit"], "Private question")
    miss = v.verify(BJ["bj-limit"], "Private question")
    assert hit["status"] == "matched" and hit["excerpt"] == FACT
    assert miss["status"] == "unconfirmed" and hit["checked_at"] == miss["checked_at"]
    assert calls == [BJ["bj-deposit"]["url"]]


def test_http_anchor_and_quote_budget(page):
    text = "The 429 status code indicates too many requests. " + "word " * 35
    calls = page(f"<pre>{text}</pre>")
    result = v.verify(BJ["http-429"], "HTTP 429")
    assert result["status"] == "matched" and len(result["excerpt"].split()) <= 22
    assert result["excerpt"] in text and "#" not in calls[0]


def test_discovered_results_require_source_body_match(page):
    row = dict(BJ["bj-deposit"], kind="web", title="押金退还", id="web-1", text="")
    page(f"<p>{FACT}</p>")
    assert v.verify(row, "押金")["status"] == "unconfirmed"
    assert v.verify(row, "押金什么时候退还")["status"] == "matched"
    assert v.verify(row, "房租如何缴纳")["status"] == "unconfirmed"


def test_reject_oversized_source(monkeypatch, page):
    monkeypatch.setattr(v, "_LIMIT", 20)
    page(FACT)
    assert v.verify(BJ["bj-deposit"], "")["status"] == "unavailable"


def test_secondary_source_is_explicit_and_fact_specific(page):
    guide = (
        "Within 21 days after move-out, the landlord must send the tenant an itemized statement."
    )
    page("<p>" + guide + "</p>")
    result = v.verify(BJ["ca-deposit"], "deposit")
    assert result["status"] == "matched" and result["secondary"] is True
    assert result["primary_status"] == "unconfirmed"
    assert result["url"].startswith("https://oag.ca.gov/")
    assert v.verify(BJ["ca-wear"], "wear")["status"] == "unconfirmed"

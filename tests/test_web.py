"""No live search engine requests; synthetic XML and source verification."""

import httpx
import pytest
from app.services import web

API = {"topic": "api", "scope": "v2"}


@pytest.fixture(autouse=True)
def reset_region(monkeypatch):
    monkeypatch.setattr(web, "_regional_until", 0)


def test_auto_search_only_uses_known_public_labels():
    assert web.public_query(API, "secret/account443 HTTP 429 contact me") == "HTTP 429"
    assert web.public_query(API, "secret ID 482") == "HTTP RFC"
    assert web.public_query({"topic": "lease", "scope": ""}, "押金") == ""
    assert (
        web.public_query({"topic": "lease", "scope": "BJ"}, "张女士的押金是 2800 吗？")
        == "押金 退还 北京市住房租赁条例"
    )


def test_only_one_approved_redirect_and_no_arbitrary_query_parameters(monkeypatch):
    seen = []

    def get(url, **kwargs):
        seen.append((url, kwargs["params"]))
        assert not kwargs["follow_redirects"] and not kwargs["trust_env"]
        req = httpx.Request("GET", url)
        if url == web._PRIMARY:
            return httpx.Response(
                302,
                request=req,
                headers={"location": web._REGIONAL + "?replace=unsafe"},
            )
        return httpx.Response(
            200,
            request=req,
            content=b"""<rss><channel>
        <item><title>HTTP 429</title><link>https://example.org/q</link></item>
        <item><title>Copy</title><link>https://example.org/q#section</link></item>
        <item><link>http://example.org/</link></item>
        <item><link>https://example.org@evil.example/</link></item>
        </channel></rss>""",
        )

    monkeypatch.setattr(httpx, "get", get)
    results = web.discover("HTTP 429")
    assert len(results) == 1 and results[0]["title"] == "HTTP 429"
    web.discover("custom public terms")
    assert [url for url, _ in seen] == [web._PRIMARY, web._REGIONAL, web._REGIONAL]
    assert seen[-1][1] == {"format": "rss", "q": "custom public terms"}
    assert seen[0][1] == seen[1][1] == {"format": "rss", "q": "HTTP 429"}


@pytest.mark.parametrize(
    "location",
    [
        "https://cn.bing.com.evil.example/search",
        "https://cn.bing.com/other",
        "http://cn.bing.com/search",
    ],
)
def test_unexpected_redirect_is_not_followed(monkeypatch, location):
    seen = []

    def get(url, **kwargs):
        seen.append(url)
        return httpx.Response(
            302, request=httpx.Request("GET", url), headers={"location": location}
        )

    monkeypatch.setattr(httpx, "get", get)
    info, extra = web.check(API, "HTTP 429", "other text", [])
    assert seen == [web._PRIMARY]
    assert not extra and info["status"] == "unavailable"


@pytest.mark.parametrize(
    "raw",
    [
        b"<html>Try later</html>",
        b"<rss/>",
        b"<rss>xml error",
        b"<!DOCTYPE rss><rss/>",
        b"<rss><item><link>https://example.com</link><title>HTTP 401</title></item></rss>",
    ],
)
def test_no_false_success_from_bad_empty_or_unrelated_feeds(monkeypatch, raw):
    monkeypatch.setattr(web, "_feed", lambda _: raw)
    info, extra = web.check(API, "HTTP 429", "HTTP 429", [])
    assert not extra and not info["results"]
    assert info["status"] == "unavailable" and info["note"]


def test_reject_unrelated_results_and_block_unverified_links_as_evidence(monkeypatch):
    body = b"""<rss><channel><item><title>Windows Security</title><link>https://other.example/security</link></item>
    <item><title>Security deposit refund</title><link>https://example.org/refund</link></item></channel></rss>"""
    monkeypatch.setattr(web, "_feed", lambda _: body)
    info, extra = web.check(
        {"topic": "lease", "scope": "CA"},
        "security deposit refund California",
        "deposit refund",
        [],
    )
    assert not extra
    assert [r["title"] for r in info["results"]] == ["Security deposit refund"]
    assert info["status"] == "searched" and not info["results"][0]["eligible"]

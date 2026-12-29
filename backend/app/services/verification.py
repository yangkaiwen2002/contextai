"""Check for matching passages on public sources, never infer legal correctness."""

from __future__ import annotations

import io
import re
import time
from datetime import UTC, datetime
from functools import lru_cache
from html.parser import HTMLParser
from typing import ClassVar
from urllib.parse import urldefrag, urlsplit

import httpx

from ..retrieval.bm25_retriever import analyze

_API = {
    "www.rfc-editor.org",
    "developer.mozilla.org",
    "docs.python.org",
    "datatracker.ietf.org",
    "www.ietf.org",
}
HOSTS = {
    ("lease", "BJ"): {
        "www.beijing.gov.cn",
        "zjw.beijing.gov.cn",
        "www.mohurd.gov.cn",
        "www.court.gov.cn",
    },
    ("lease", "CA"): {
        "leginfo.legislature.ca.gov",
        "oag.ca.gov",
        "selfhelp.courts.ca.gov",
        "courts.ca.gov",
        "www.courts.ca.gov",
        "www.dre.ca.gov",
    },
    ("handbook", "HK"): {"www.labour.gov.hk", "www.gov.hk"},
    ("handbook", "BJ"): {"rsj.beijing.gov.cn", "www.beijing.gov.cn"},
    ("api", "*"): _API,
    ("travel", "HK"): {"www.ird.gov.hk", "www.gov.hk"},
    ("travel", "BJ"): {"beijing.chinatax.gov.cn", "www.chinatax.gov.cn"},
    ("warranty", "*"): {"www.samr.gov.cn", "www.consumer.org.hk", "www.gov.cn"},
    ("general", ""): _API | {"www.gov.hk", "www.beijing.gov.cn", "www.gov.cn"},
}
_LIMIT = 2_000_000
_CACHE_SECONDS = 900


def allowed(url: str, topic: str, scope: str) -> bool:
    """Check the entire authority, not a suffix. No credentials or custom ports."""
    if not isinstance(url, str) or len(url) > 1800 or re.search(r"[\s\\\x00-\x1f\x7f]", url):
        return False
    hosts = HOSTS.get((topic, "*" if topic in ("api", "warranty") else scope), set())
    try:
        parts = urlsplit(url)
        return parts.scheme == "https" and parts.netloc.lower() in hosts
    except ValueError:
        return False


class _Page(HTMLParser):
    """Retain visible paragraph boundaries, including inside RFC pre blocks."""

    excluded: ClassVar = {
        "script",
        "style",
        "head",
        "nav",
        "aside",
        "footer",
        "template",
        "noscript",
        "svg",
    }
    blocks: ClassVar = {
        "p",
        "li",
        "tr",
        "div",
        "br",
        "h1",
        "h2",
        "h3",
        "h4",
        "pre",
        "section",
    }

    def __init__(self):
        super().__init__()
        self.skip = 0
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag in self.excluded:
            self.skip += 1
        if not self.skip and tag in self.blocks:
            self.parts.append("\n\n")

    def handle_endtag(self, tag):
        if tag in self.excluded:
            self.skip = max(0, self.skip - 1)
        if not self.skip and tag in self.blocks:
            self.parts.append("\n\n")

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)


def _extract(raw, mime, encoding):
    if mime == "application/pdf":
        from pypdf import PdfReader
        from pypdf.errors import PyPdfError

        try:
            reader = PdfReader(io.BytesIO(raw))
            return "\n\n".join(page.extract_text() for page in reader.pages[:5])
        except (PyPdfError, OSError, KeyError, IndexError, TypeError) as exc:
            raise ValueError("PDF unreadable") from exc
    if mime == "text/plain":
        return raw.decode(encoding)
    if mime not in {"text/html", "application/xhtml+xml"}:
        raise ValueError("Unexpected content type")
    parser = _Page()
    parser.feed(raw.decode(encoding))
    parser.close()
    return "".join(parser.parts)


def _now():
    return datetime.now(UTC).isoformat()


@lru_cache(maxsize=16)
def _fetch(url: str, bucket: int):
    """Only public URLs are cached. The bucket expires entries within 15 minutes."""
    headers = {
        "User-Agent": "ContextAI/1.0 (official source reference check)",
        "Accept": "text/html, text/plain",
        "Accept-Language": "zh-CN, en;q=0.8",
        "Accept-Encoding": "identity",
    }
    start = time.monotonic()
    with httpx.stream(
        "GET",
        url,
        headers=headers,
        timeout=httpx.Timeout(3.5, connect=2.5),
        trust_env=False,
        follow_redirects=False,
    ) as response:
        response.raise_for_status()
        if response.status_code != 200:
            raise ValueError("Incomplete response")
        raw = bytearray()
        for block in response.iter_bytes(chunk_size=32768):
            if len(raw) + len(block) > _LIMIT or time.monotonic() - start > 5:
                raise ValueError("Source too large or slow")
            raw.extend(block)
        mime = response.headers.get("content-type", "").split(";")[0].lower()
        text = _extract(bytes(raw), mime, response.encoding or "utf-8")
    return text[:_LIMIT], _now()


# Each expression names one substantive assertion, including relevant quantities.
# A changed rule should produce "unconfirmed", even on a known, reachable page.
_FACT = {
    "ca-deposit-guide": r"Within 21 days after move-out, the landlord must send",
    "bj-deposit": r"住房租赁企业.{0,16}返还住房后(?:三|3)个工作日内.{0,15}退还剩余押金",
    "bj-itemize": r"拟扣除押金的.{0,20}费用明细",
    "bj-confirm": r"承租人应当.{0,28}押金退还意见后3个工作日内确认",
    "bj-limit": r"押金一般不得超过一个月租金",
    "bj-filing": r"住房租赁合同订立之日起三十日内.{0,65}租赁登记备案",
    "bj-direct": r"押金的数额、返还时间以及扣减押金的情形",
    "bj-advance": r"超过3个月.{0,72}监管.{0,4}账户",
    "bj-access": r"不得擅自进入租赁住房",
    "bj-forced": r"中断供水.{0,30}供电|停止供水.{0,30}供电",
    "bj-access-check": r"定期.{0,12}房屋使用情况",
    "bj-wear": r"租赁物受到损耗.{0,15}不承担赔偿责任",
    "bj-validity": r"登记备案手续.{0,12}不影响合同的效力",
    "bj-repair": r"出租人应当履行租赁物的维修义务",
    "bj-term": r"租赁期限不得超过二十年",
    "ca-deposit": r"21 calendar days after the tenant (?:has )?vacat",
    "ca-wear": r"(?:exclusive of|except for|excluding|not include) ordinary wear and tear",
    "ca-cleaning": r"return the unit to the same level of cleanliness",
    "ca-photos": r"July 1, 2025.{0,45}photograph",
    "ca-inspection": r"two weeks before the (?:termination|end)",
    "ca-lockout": r"chang(?:e|ing) (?:your|the) locks",
    "ca-repair": r"(?:working|functioning) (?:door )?locks",
    "ca-increase": r"5% (?:plus|\+) (?:a |the )?(?:cost|change|percentage)",
    "ca-limit": r"(?:limit|more than|equal to|up to).{0,30}one month.s rent",
    "ca-retaliation": r"retaliat\w* against (?:you|a tenant|tenants)",
    "http-retry-after": r"Retry-After.{0,60}(?:wait|delay-seconds)",
    "http-idempotence": r"method is idempotent|method is considered idempotent",
    "http-etag": r"ETag.{0,45}entity tag",
    "http-link": r"Link.{0,40}header field.{0,35}(?:link|seriali)",
    "json-keys": r"names within an object should be unique",
    "json-encoding": r"MUST be encoded using UTF-8",
    "http-problem-details": r"application/problem\+json",
}


def _clip(passage: str, start: int, end: int) -> str:
    if re.search(r"[\u3400-\u9fff]", passage):
        left = max(0, min(start - 40, len(passage) - 150))
        return passage[left : left + 150] if left + 150 >= end else ""
    words = list(re.finditer(r"\S+", passage))
    index = next(i for i, m in enumerate(words) if m.end() > start)
    left = max(0, min(index - 3, len(words) - 22))
    right = words[min(left + 21, len(words) - 1)].end()
    return passage[words[left].start() : right] if right >= end else ""


def _passages(text):
    for part in re.split(r"\n\s*\n", text):
        paragraph = " ".join(part.split())
        if len(paragraph) >= 20:
            yield paragraph


def _excerpt(row, query, text):
    key = row["id"]
    fact = _FACT.get(key)
    if re.fullmatch(r"http-\d{3}", key):
        fact = rf"\b{key[-3:]}\b.{{0,52}}status code indicates"
    if row.get("kind") == "web" and row.get("topic") == "api":
        codes = set(re.findall(r"(?<!\d)[345]\d{2}(?!\d)", query))
        if len(codes) == 1:
            code = codes.pop()
            fact = rf"\b{code}\b.{{0,52}}status code indicates"
    if fact:
        pattern = re.compile(fact, re.IGNORECASE)
        for part in _passages(text):
            match = pattern.search(part)
            if match:
                return _clip(part, *match.span())
        return ""
    if row.get("kind") != "web":
        return ""
    # Newly discovered sources have no audited phrase. Require at least two
    # distinct, non-generic concepts within the excerpt itself.
    terms = analyze(query)[0].keys() - {
        "北京",
        "加州",
        "租赁",
        "合同",
        "房屋",
        "住房",
        "接口",
        "http",
        "法律",
        "规定",
        "问题",
        "政策",
        "租房",
        "法规",
        "网页",
        "京市",
        "tenant",
        "tenants",
        "california",
        "beijing",
        "landlord",
    }
    if len(terms) < 2:
        return ""
    best = ""
    count = 1
    for part in _passages(text[:300_000]):
        if len(part) > 8000:
            continue
        _, forms = analyze(part)
        common = terms & forms.keys()
        if len(common) <= count:
            continue
        first = min(part.index(word) for term in common for word in forms[term])
        snippet = _clip(part, first, first + 1)
        matches = terms & analyze(snippet)[0].keys()
        if len(matches) > count:
            best, count = snippet, len(matches)
    return best


def _check(row: dict, query: str) -> dict:
    """Compare against public text. Only the original URL is ever requested."""
    url = row.get("url") or ""
    result = {
        "status": "blocked",
        "url": url,
        "excerpt": "",
        "checked_at": _now(),
        "detail": "来源不在当前主题与地区的许可范围内。",
    }
    if not allowed(url, row["topic"], row["scope"]):
        return result
    try:
        text, stamp = _fetch(urldefrag(url).url, int(time.monotonic() // _CACHE_SECONDS))
        excerpt = _excerpt(row, query, text)
    except (httpx.HTTPError, httpx.InvalidURL, ValueError, LookupError, TimeoutError):
        return dict(
            result,
            status="unavailable",
            detail="暂时无法读取原始页面，请直接查看来源。",
        )
    if not excerpt:
        return dict(
            result,
            status="unconfirmed",
            checked_at=stamp,
            detail="页面可访问，但未找到可核对的关键表述。",
        )
    label = "检索词" if row.get("kind") == "web" else "关键表述"
    return dict(
        result,
        status="matched",
        excerpt=excerpt,
        checked_at=stamp,
        detail=f"允许的来源中匹配到{label}，仅供原文对照。请另行确认全文、时效与适用条件。",
    )


_CA_GUIDE = "https://oag.ca.gov/system/files/media/Know-Your-Rights-Security-Deposits-English.pdf"


def verify(row: dict, query: str) -> dict:
    """Keep a secondary authority separate from an inaccessible primary text."""
    primary = _check(row, query)
    if row["id"] != "ca-deposit" or primary["status"] not in {"unavailable", "unconfirmed"}:
        return primary
    alt = _check({**row, "url": _CA_GUIDE, "id": "ca-deposit-guide"}, query)
    if alt["status"] != "matched":
        return primary
    return {
        **alt,
        "secondary": True,
        "primary_status": primary["status"],
        "detail": "未直接核对到法条。此处匹配的是加州司法部指南第 1 页的 21 天期限，请另查具体适用条件。",
    }

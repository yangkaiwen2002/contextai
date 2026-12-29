"""Public search labels are separate from the private question and evidence."""

import re
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from time import monotonic
from urllib.parse import unquote, urldefrag, urlsplit
from xml.etree import ElementTree

import httpx

from ..retrieval.bm25_retriever import analyze
from .verification import allowed, verify

LABELS = {
    ("lease", "BJ"): "北京市住房租赁条例",
    ("lease", "CA"): "California tenant law",
    ("travel", "HK"): "香港差旅费报销",
    ("travel", "BJ"): "北京差旅费报销",
    ("handbook", "HK"): "香港劳工处 雇佣",
    ("handbook", "BJ"): "北京人社 劳动",
    ("api", ""): "HTTP RFC",
    ("warranty", ""): "产品售后 保修",
}

# Map to fixed public vocabulary. Never concatenate a filename, document
# address, selected excerpt or arbitrary question text into the search.
TERMS = [
    (r"供应商|报价|采购|procurement", "采购 报价 评审", "procurement bid evaluation"),
    (
        r"回归测试|上线|发布|regression test",
        "软件发布 回归测试",
        "software release regression testing",
    ),
    (r"recall@|召回率|mrr|检索方案", "信息检索 Recall MRR", "information retrieval Recall MRR"),
    (r"会议纪要|meeting minutes", "会议纪要", "meeting minutes"),
    (r"预算|budget", "预算管理", "budget"),
    (r"机器学习|machine learning", "机器学习", "machine learning"),
    (r"人工智能|大语言模型|llm", "大语言模型", "large language models"),
    (r"押金|按金|deposit", "押金 退还", "security deposit refund"),
    (r"备案|登记|register", "租赁登记备案", "rental registration"),
    (r"维修|repair|broken", "房屋维修", "rental repairs"),
    (r"扣款|磨损|deduct|wear", "押金 扣款", "ordinary wear deductions"),
    (r"涨租|涨幅|rent increase", "租金 涨幅", "rent increase limits"),
    (r"退房|move.out", "退房", "move out"),
    (r"休假|年假|leave", "年假", "annual leave"),
    (r"远程|remote", "远程办公", "remote work"),
    (r"培训|training", "培训津贴", "training"),
    (r"酒店|住宿|hotel", "差旅费 住宿凭证", "hotel receipts"),
    (r"超时|重试|retry", "Retry-After", "Retry-After"),
    (r"分页|pagination", "pagination Link", "pagination Link"),
    (r"限流|rate limit", "限流", "rate limiting"),
    (r"认证|authentication", "认证", "authentication"),
    (r"etag", "ETag", "ETag"),
    (r"质保|保修|warranty", "保修期限", "warranty"),
    (r"报销|receipt", "发票", "receipts"),
    (r"向量|embedding", "向量检索", "embedding"),
    (r"bm25", "BM25", "BM25"),
    (r"检索增强|\brag\b", "RAG", "RAG"),
]
_CODES = re.compile(
    r"(?<![0-9a-z])(?:304|400|401|403|404|409|412|413|415|422|429|500|502|503|504)(?![0-9a-z])",
    re.IGNORECASE,
)


def public_query(doc, question):
    topic, scope = doc["topic"], doc["scope"]
    if topic in ("lease", "travel", "handbook") and (topic, scope) not in LABELS:
        return ""
    if topic == "api":
        code = _CODES.search(question)
        if code:
            return f"HTTP {code.group()}"
    label = LABELS.get((topic, scope), LABELS.get((topic, ""), ""))
    tags = [
        en if scope == "CA" or topic == "api" else zh
        for p, zh, en in TERMS
        if re.search(p, question, re.IGNORECASE)
    ]
    # Some regional feeds match almost exclusively on the first concept.
    # Start with the subject to avoid generic city portal results.
    return " ".join([*tags[:4], label]).strip()


_PRIMARY = "https://www.bing.com/search"
_REGIONAL = "https://cn.bing.com/search"
_regional_until = 0.0


def _feed(words):
    """Accept a single regional Bing redirect. Never replay an arbitrary Location."""
    global _regional_until

    def request(endpoint):
        return httpx.get(
            endpoint,
            params={"format": "rss", "q": words},
            timeout=5,
            trust_env=False,
            follow_redirects=False,
        )

    endpoint = _REGIONAL if monotonic() < _regional_until else _PRIMARY
    response = request(endpoint)
    if endpoint == _PRIMARY and response.status_code in (301, 302, 303, 307, 308):
        target = urlsplit(response.headers.get("location", ""))
        if (target.scheme, target.netloc, target.path) != (
            "https",
            "cn.bing.com",
            "/search",
        ):
            raise ValueError("Unexpected search redirect")
        response = request(_REGIONAL)
        if response.status_code == 200:
            # Remember only the service region, never the query or cookies.
            _regional_until = monotonic() + 600
    return response.raise_for_status().content


def discover(words):
    raw = _feed(words)
    if len(raw) > 600_000 or b"<!DOCTYPE" in raw.upper():
        raise ValueError("Invalid feed")
    root = ElementTree.fromstring(raw)
    if root.tag != "rss":
        raise ValueError("Not an RSS response")
    result = []
    seen = set()
    for item in list(root.iter("item"))[:10]:
        url = (item.findtext("link") or "").strip()
        if len(url) > 1600 or re.search(r"[\s\\\x00-\x1f\x7f]", url):
            continue
        try:
            p = urlsplit(url)
            if (
                p.scheme != "https"
                or not p.hostname
                or p.username is not None
                or p.port is not None
            ):
                continue
            base = urldefrag(url).url
        except ValueError:
            continue
        if base not in seen:
            seen.add(base)
            # RSS descriptions never enter the response or model context.
            result.append(
                {
                    "url": url,
                    "title": (item.findtext("title") or p.hostname)[:130],
                    "domain": p.hostname,
                }
            )
    return result


def _relevance(words, hit):
    """Downrank broad location matches and require a specific code if requested."""
    label = hit["title"] + " " + unquote(urlsplit(hit["url"]).path)
    code = _CODES.search(words)
    if code and not re.search(r"(?<!\d)" + code.group() + r"(?!\d)", label):
        return 0
    wanted = analyze(words)[0].keys()
    overlap = wanted & analyze(label)[0].keys()
    generic = {
        "http",
        "rfc",
        "接口",
        "beijing",
        "california",
        "北京",
        "京市",
        "香港",
        "tenant",
        "security",
        "law",
    }
    if "security deposit" in words.lower() and "押金" not in overlap:
        return 0
    if wanted - generic and not overlap - generic:
        return 0
    if re.search(r"翻译|英语单词|词典|dictionary|什么意思", label, re.IGNORECASE):
        return 0
    return len(overlap)


def check(doc, words, query, local):
    info = {
        "query": words,
        "engine": "Bing",
        "status": "skipped",
        "results": [],
        "checked_at": datetime.now(UTC).isoformat(),
    }
    refs = [r for r in local if r["kind"] == "official"][:3]
    if not words:
        info["note"] = "未提取到可公开的主题，或地区未确认。可以自行填写公开搜索词。"
        return info, []
    additions = []
    with ThreadPoolExecutor(max_workers=5) as pool:
        discovery = pool.submit(discover, words)
        checks = [(r, pool.submit(verify, r, query)) for r in refs]
        try:
            results = discovery.result(timeout=8)
        except (
            httpx.HTTPError,
            httpx.InvalidURL,
            ValueError,
            ElementTree.ParseError,
            TimeoutError,
        ):
            info.update(
                status="unavailable",
                note="搜索服务暂时不可用。仍会独立核对知识库的原始链接。",
            )
            results = []
        scores = {hit["url"]: _relevance(words, hit) for hit in results}
        seen = {urldefrag(r["url"]).url for r in refs}
        for hit in results:
            hit["eligible"] = allowed(hit["url"], doc["topic"], doc["scope"])
        results.sort(
            key=lambda h: (
                bool(scores[h["url"]]),
                h["eligible"],
                scores[h["url"]],
            ),
            reverse=True,
        )
        for i, hit in enumerate(results):
            base = urldefrag(hit["url"]).url
            if not hit["eligible"] or base in seen or len(checks) >= len(refs) + 2:
                continue
            seen.add(base)
            row = {
                **hit,
                "scope": doc["scope"],
                "topic": doc["topic"],
                "kind": "web",
                "id": f"web-{i}",
                "source": hit["domain"],
                "text": "",
                "keywords": [],
            }
            checks.append((row, pool.submit(verify, row, query)))
        for row, future in checks:
            try:
                v = future.result(timeout=6)
            except (
                httpx.HTTPError,
                httpx.InvalidURL,
                OSError,
                ValueError,
                LookupError,
                RuntimeError,
            ):
                v = {
                    "status": "unavailable",
                    "url": row["url"],
                    "detail": "未能核对网页内容",
                    "excerpt": "",
                    "checked_at": info["checked_at"],
                }
            row["verification"] = v
            for hit in results:
                if hit["url"] == row["url"]:
                    hit["verification"] = v
            if row["kind"] == "web" and v["status"] == "matched" and v["excerpt"]:
                row["text"] = v["excerpt"]
                additions.append(row)
    if info["status"] != "unavailable":
        leads = [
            h
            for h in results
            if scores[h["url"]] or h.get("verification", {}).get("status") == "matched"
        ]
        if leads:
            info.update(status="searched", results=leads)
            if not additions:
                info["note"] = "找到相关链接，尚无新增可引用的网页原文。"
        else:
            info.update(
                status="unavailable",
                note="搜索未返回相关链接。仅展示本地资料和原始来源核对结果。",
            )
    return info, additions

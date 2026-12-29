"""One intended reference per question, fixed independently from the search results."""

from ..library import examples, references
from ..pipeline.embedder import get_embedder
from ..retrieval.workspace import detect, search

CASES = [
    ("lease-bj", "企业应在多长时间内退还押金？", "bj-deposit"),
    ("lease-bj", "扣款时要列出哪些费用明细？", "bj-itemize"),
    ("lease-bj", "租赁合同备案期限是多久？", "bj-filing"),
    ("lease-ca", "When should the tenant get the deposit back?", "ca-deposit"),
    ("lease-ca", "Is ordinary wear and tear deductible?", "ca-wear"),
    ("lease-ca", "房东不维修漏水怎么办？", "ca-repair"),
    ("api-v1", "How does pagination work?", "v1-page"),
    ("api-v2", "如何用游标分页？", "v2-page"),
    ("api-v1", "HTTP 429 限流是多少？", "v1-limit"),
    ("api-v2", "429 后如何重试？", "v2-limit"),
    ("handbook-hk", "每周能远程办公几天？", "hk-remote"),
    ("handbook-bj", "培训津贴预算是多少？", "bj-study"),
    ("travel-hk", "跨境酒店住宿额度？", "hk-hotel"),
    ("travel-bj", "报销凭证需要什么材料？", "bj-proof"),
    ("warranty-plus", "意外跌落摔坏能保修吗？", "plus-drop"),
    ("warranty-standard", "耳机主机保修期限？", "standard-cover"),
]


def benchmark(mode):
    all_refs = references()
    docs = {r["id"]: r for r in examples()}
    e = get_embedder()
    cases = []
    for idx, question, expected in CASES:
        doc = docs[idx]
        route = detect(doc["text"], doc["title"])
        pool = [
            r
            for r in all_refs
            if r["topic"] == route["topic"] and r["scope"] in {route["scope"], "*"}
        ]
        hits = search(question, pool, mode, e, limit=3)
        rank = next((i for i, r in enumerate(hits, 1) if r["id"] == expected), None)
        cases.append(
            dict(
                question=question,
                doc=doc["title"],
                expected=expected,
                rank=rank,
                route=route["scope"] == doc["scope"] and route["topic"] == doc["topic"],
                hits=[dict(id=r["id"], title=r["title"]) for r in hits],
            )
        )
    n = len(cases)
    return dict(
        mode=mode,
        cases=cases,
        count=n,
        recall=sum(bool(c["rank"]) for c in cases) / n,
        mrr=sum(1 / c["rank"] for c in cases if c["rank"]) / n,
        routing=sum(c["route"] for c in cases) / n,
    )

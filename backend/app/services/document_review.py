"""Answer a checklist from located clauses, keeping every entry independently citable."""

import re

from ..retrieval.bm25_retriever import normalize
from .reading import build_reading

_TOPICS = {
    "rent": ("房租", r"房租|租金|月租|交租|租多少钱|付租"),
    "deposit": ("押金", r"押金|按金|保证金|退押|退还押款"),
    "exit": (
        "提前退租",
        r"提前.{0,6}(?:搬|退租|退房|解约|离开)|中途退|提前走|提早搬|没到期.{0,8}搬",
    ),
    "term": ("租期", r"租期|租多久|哪天开始租|何时起租|搬入|拿钥匙"),
    "renew": ("续租", r"续租|续约|到期还租"),
    "repair": ("维修", r"谁来修|维修|报修|坏了找谁"),
    "handover": ("退房交接", r"退房交接|交接单|交还钥匙|恢复原状"),
    "bills": ("住进去以后的费用", r"水电|物业费|燃气费|网费"),
    "penalty": ("违约费用", r"违约金|滞纳金|逾期|迟交|迟付"),
    "notice": ("影响范围和时间", r"停水|停电|复水|恢复|停气|封路|暂停服务|受影响"),
    "expense": ("能报销多少", r"住宿费|能报多少|报销金额|酒店|房费|超标|差旅费"),
    "evidence": ("凭证和材料", r"材料|结账单|凭证|发票|单据|收据|要补什么"),
    "warranty": ("保修期限", r"保修期|保修多久|保到|质保|哪天开始保修|保修从"),
    "coverage": ("是否免费维修", r"免费修|免费维修|摔坏|摔落|跌落|维修费|自己付钱|检测"),
    "deadline": ("办理期限", r"截止|最晚提交|提交期限|办理期限"),
    "refund": ("退款条件", r"退款|退钱|取消订单"),
    "pay": ("工资", r"薪资|薪酬|工资|发薪"),
    "schedule": ("工作时间", r"上班|排班|工时|加班"),
    "leave": ("休假和办公安排", r"休假|请假|年假|居家办公"),
    "resign": ("离职", r"离职|辞职|辞退"),
}
_GROUPS = {
    "lease": "rent deposit exit term renew repair handover bills penalty",
    "travel": "expense evidence deadline refund",
    "warranty": "warranty coverage evidence refund",
    "handbook": "pay schedule leave resign evidence deadline expense",
}
_REFERENCE = re.compile(
    r"法[律规]|当地规定|是否合法|合不合法|依法|知识库|查网页|联网|网上|外部资料|参考资料|"
    r"政府|对比政策|按政策|法定|最高限额|法律依据|公开资料"
)
_NUMBERED = re.compile(r"(?:^|[\n。！?？;；])\s*[（(]?[0-9一二三四五六七八九十]{1,2}[.、)）]\s*")


def _requests(text, topic, points):
    """Keep the user's order. Recognize the draft's questions and free-form variants."""
    names = _GROUPS[topic].split() if topic in _GROUPS else list(points)
    blocks = _NUMBERED.split(text)
    numbered = len(blocks) > 2
    found = []
    for index, block in enumerate(blocks[1:] if numbered else [text], 1):
        exact = [
            (block.index(normalize(p["ask"])), key)
            for key, p in points.items()
            if normalize(p["ask"]) in block
        ]
        matches = exact or [
            (m.start(), key)
            for key in names
            if key in _TOPICS
            if (m := re.search(_TOPICS[key][1], block))
        ]
        # An early-exit penalty belongs to the exit clause, not a late rent penalty.
        if any(k == "exit" for _, k in matches) and not re.search(r"逾期|迟交|迟付", block):
            matches = [(i, k) for i, k in matches if k != "penalty"]
        for _, key in sorted(matches):
            if key not in found:
                found.append(key)
        if numbered and not matches and block.strip():
            found.append(f"unknown-{index}")
    return found


def _topic(key, p):
    return _TOPICS[key][0] if key in _TOPICS else p["title"]


def review_questions(d, question, previous=()):
    """Only short-circuit a multi-part document reading. External checks use regular QA."""
    if d["role"] != "document" or d["topic"] == "api" or not re.search("[一-鿿]", question):
        return None
    text = normalize(question)
    if _REFERENCE.search(text):
        return None
    reading = build_reading(d)
    indexed = {p["key"]: p for p in reading["points"]}
    requested = _requests(text, d["topic"], indexed)
    if (
        previous
        and not requested
        and re.search("能扣|扣哪些|退给我|拿回多少|退多少|退回多少", text)
        and any(p["key"] == "deposit" for p in previous)
    ):
        requested = ["deposit"]
    repeated = previous and len(requested) == 1 and any(i["key"] == requested[0] for i in previous)
    if not repeated and (
        len(requested) < 2
        or not re.search(r"[?？]+.+|\n|、|;|；|分别|以及|和|还有|另外|，|,", text)
    ):
        return None
    if not any(k in indexed for k in requested):
        return None
    items, sources = [], []
    seen = {}
    for key in requested:
        p = indexed.get(key)
        ids = []
        for quote in p["quotes"] if p else []:
            page, value = quote["page"], quote["text"]
            if not 1 <= page <= len(d["pages"]) or value not in d["pages"][page - 1]:
                continue
            pair = (page, value)
            if pair not in seen:
                seen[pair] = len(sources) + 1
                label = p["title"]
                if d["title"].lower().endswith(".pdf"):
                    label = f"第 {page} 页 · " + label
                sources.append(
                    dict(
                        id=f"{d['id']}.review.{len(sources)}",
                        doc_id=d["id"],
                        title=d["title"],
                        kind="document",
                        text=value,
                        source=label,
                        page=page,
                        scope=d["scope"],
                        topic=d["topic"],
                    )
                )
            ids.append(seen[pair])
        if not p or len(ids) != len(p["quotes"]):
            title = _topic(key, p) if key in _TOPICS else f"第 {key.split('-')[-1]} 个问题"
            items.append(
                dict(
                    key=key,
                    title=title,
                    status="missing",
                    sources=[],
                    answer="没有定位到能回答这一项的条款。",
                    action="核对补充条款，或请对方书面确认。",
                )
            )
            continue
        items.append(
            dict(
                key=key,
                title=_topic(key, p),
                status=p["status"],
                sources=ids,
                pages=sorted({sources[n - 1]["page"] for n in ids})
                if d["title"].lower().endswith(".pdf")
                else [],
                answer=p["answer"],
                action=p["action"],
            )
        )
    if not sources:
        return None
    unresolved = [i["title"] for i in items if i["status"] != "stated"]
    if unresolved:
        summary = "、".join(unresolved[:3]) + ("等" if len(unresolved) > 3 else "") + "还需要确认。"
    else:
        summary = "这份文件中找到了相关条款。"
    if (
        repeated
        and requested == ["deposit"]
        and "押金金额留空，退款天数待确认" in indexed["deposit"]["brief"]
    ):
        summary = "还算不出能拿回多少钱，也不能确定最晚哪天退。"
    if reading["is_template"]:
        summary = "这是示范文本。" + summary
    return dict(review_summary=summary, review_items=items, sources=sources)


def render_review(review):
    lines = [review["review_summary"]]
    for n, item in enumerate(review["review_items"], 1):
        refs = " ".join(f"[{i}]" for i in item["sources"])
        pages = "（第 " + "、".join(map(str, item["pages"])) + " 页）" if item.get("pages") else ""
        lines.append(
            f"{n}. {item['title']}{pages}　{item['answer']} {refs}\n下一步　{item['action']}"
        )
    return "\n\n".join(lines)

"""Cited comparisons for a few explicitly recognised, like-for-like facts.

Only compare the selected document with the expected in-scope library record.
A missing trigger, unit, role or unambiguous value suppresses the comparison.
These are separate from model claims and never change the retrieved sources.
"""

import re
from decimal import Decimal

from ..retrieval.bm25_retriever import normalize

_DEPOSIT = re.compile(r"押金|按金|\bdeposit\b")
_TIMING = re.compile(
    r"几天|多久|何时|什么时候|啥时候|期限|时限|多长时间|[0-9]+\s*(?:个)?(?:工作日|天|日)|"
    r"退还|退回|拿回|退押|几日|哪天|\b(when|deadline|how long|days?|due back|timing|return|refund)\b"
)
_HOTEL = re.compile(r"住宿|酒店|房费|旅馆|\b(hotel|lodging|room rate)\b")
_LIMIT = re.compile(
    r"上限|超标|超过|超出|超额|超预算|标准|限额|封顶|报多少|多少[钱元]|"
    r"\b(cap|limit|maximum|above|over|exceed\w*|allowance|within|how much)\b"
)
# Keep ordinary, business and explicitly calendar-day wording distinct.
_DAYS = re.compile(
    r"(?<![\d.,~\-/])([1-9]\d{0,2})\s*(?:个\s*)?"
    r"(工作日|自然日|日历日|天|日|business days?\b|working days?\b|calendar days?\b|days?\b)"
)
_MOVE = re.compile(
    r"(?:退房|搬离|搬出|交房|交还(?:房屋|住房)|返还(?:房屋|住房)|退租)后(?:的)?\s*\d|"
    r"days?\s+(?:of|after|following)\s+(?:the )?(?:tenant )?(?:vacat\w*|mov(?:e[sd]?|ing)[ -]out)"
)
_RETURN = re.compile(
    r"(?:退还|退回|返还)(?:剩余|全部|剩下的|扣抵[^,。]{1,20}后的)?[押按]金|[押按]金(?:余额)?(?:应|将|须|予以)?(?:退还|退回|返还)|"
    r"\b(?:return|refund) (?:the |any )?(?:remaining )?(?:security )?(?:deposit|balance)\b|"
    r"\bdeposit (?:will|must|shall|is to) be (?:returned|refunded)\b"
)
_ENTERPRISE = re.compile(
    r"(?:出租方|出租人|甲方\s*\(出租[人方]\))\s*[:为]\s*[\u4e00-\u9fffA-Za-z0-9()· ]{0,28}?"
    r"(?:住房租赁(?:企业|(?:有限)?公司)|房屋租赁(?:企业|(?:有限)?公司))"
)
_MONEY = r"([1-9]\d{0,2}(?:,\d{3})+|[1-9]\d{0,7})(\.\d{1,2})?\s*(港元|元人民币|人民币元|港币)"
_CLAIM = re.compile(
    r"(?:酒店|住宿)(?:含税房费|费含税|房费含税)(?:合计|共计|折合|为|[:])?\s*" + _MONEY
)
_CAP = re.compile(r"酒店住宿费含税上限为每人每晚\s*" + _MONEY)


def _duration(text):
    """Return a single deposit deadline measured from vacating the premises."""
    total = set()
    if not _DEPOSIT.search(text):
        return None
    previous = ""
    for clause in re.split(r"[。;!?\n]|\.(?!\d)", text):
        related = _DEPOSIT.search(clause) or (
            "balance" in clause and _DEPOSIT.search(previous)
        )
        previous = clause
        if not (related and _RETURN.search(clause) and _MOVE.search(clause)):
            continue
        periods = _DAYS.findall(clause)
        if len(periods) != 1 or re.search(
            r"\d\s*(?:to|or|至|到|[-–—~])\s*\d|如遇|除非|不予|不可|不退|不得退|"
            r"不再|不应退|不需|不返|延迟|绝不|不.{0,6}退还|至少|约为|大约|左右|"
            r"\b(?:about|approximately|at least|might|may|never)\b|\b(not|unless|if)\b",
            clause,
        ):
            return None
        number, unit = periods[0]
        if unit.startswith(("工作", "working", "business")):
            tag = "work"
        elif unit.startswith(("自然", "日历", "calendar")):
            tag = "calendar"
        else:
            tag = "days"
        total.add((int(number), tag))
    return next(iter(total)) if len(total) == 1 else None


def _period(value, zh):
    number, unit = value
    if zh:
        return (
            f"{number} "
            + {"work": "个工作日", "calendar": "个自然日", "days": "天"}[unit]
        )
    return (
        f"{number} "
        + {"work": "business ", "calendar": "calendar ", "days": ""}[unit]
        + ("day" if number == 1 else "days")
    )


def _deposit(docs, ref, scope, zh):
    deadlines = [(n, period) for n, text in docs if (period := _duration(text))]
    rule = _duration(ref)
    if len(deadlines) != 1 or not rule:
        return []
    n, written = deadlines[0]
    sources = [n]
    if any(re.search(r"商铺|商业租赁|\bcommercial lease\b", t) for _, t in docs):
        return []
    if scope == "BJ":
        enterprise = next((idx for idx, t in docs if _ENTERPRISE.search(t)), None)
        if not enterprise or any(
            re.search(
                r"个人房东|自然人|个人直租|个体房东|私人房东|出租[方人]\s*[:为]\s*个人",
                t,
            )
            for _, t in docs
        ):
            return []
        if enterprise != n:
            sources.append(enterprise)
    if (written[1] == "work") != (rule[1] == "work"):
        return []
    contract, limit = _period(written, zh), _period(rule, zh)
    if zh:
        jurisdiction = "北京住房租赁企业" if scope == "BJ" else "加州住宅租赁"
        notice = f"交还住房后，合同约定的押金退还期限为 {contract}。{jurisdiction}的法规摘要列出的期限为 {limit}。"
        if written[0] > rule[0]:
            notice += "合同写的期限更长，请核对原条文和适用条件。"
    else:
        jurisdiction = (
            "Beijing housing rental enterprises"
            if scope == "BJ"
            else "California residential leases"
        )
        notice = f"The lease specifies {contract} after move-out for the deposit refund. The rule summarized for {jurisdiction} gives {limit}."
        if written[0] > rule[0]:
            notice += " The lease gives more time. Check the original rule and its applicability."
    return [{"text": notice, "sources": sources}]


def _amount(match):
    whole, fraction, currency = match
    return Decimal(whole.replace(",", "") + (fraction or "")), "HKD" if currency in {
        "港币",
        "港元",
    } else "CNY"


def _hotel(docs, ref, scope, zh):
    items = [(i, t, m) for i, t in docs for m in _CLAIM.findall(t)]
    caps = _CAP.findall(ref)
    if len(items) != 1 or len(caps) != 1:
        return []
    index, body, match = items[0]
    # Never convert, divide a total, or infer nights from check-in dates.
    nights = re.findall(r"([0-9]+|[一二两三四五六七八九十]+)\s*晚", body)
    if nights not in (["1"], ["一"]):
        return []
    all_text = "\n".join(t for _, t in docs)
    if re.search(
        r"多人|(?:\d{2,}|[2-9二两三四五六七八九十])\s*(?:人|间|晚)|拼房|分摊|双人|每位|多间|"
        r"预计|估计|预算|未税|不含税|更正|取消|已退款",
        all_text,
    ):
        return []
    paid, currency = _amount(match)
    cap, units = _amount(caps[0])
    if currency != units:
        return []
    if zh:
        unit = "港元" if currency == "HKD" else "元人民币"
        office = "北京" if scope == "BJ" else "香港"
        status = "超出上限" if paid > cap else "未超出上限"
        text = f"单晚含税房费为 {paid:,} {unit}。{office}办公室示例标准为每人每晚 {cap:,} {unit}。按单人入住计算，{status}。"
    else:
        office = "Beijing" if scope == "BJ" else "Hong Kong"
        status = "above" if paid > cap else "within"
        text = f"The one-night charge including tax is {currency} {paid:,}. For one guest, this is {status} the {office} office’s sample limit of {currency} {cap:,} per person per night."
    return [{"text": text, "sources": [index]}]


def compare(question: str, hits: list[dict]) -> list[dict]:
    """Return optional comparison notices with one-based indices into hits."""
    q = normalize(question)
    zh = bool(re.search(r"[一-鿿]", q))
    if _DEPOSIT.search(q) and _TIMING.search(q):
        if re.search(
            r"何时交|多久交|什么时候交|什么时候付|缴纳|何时缴|何时付|什么时候缴|\b(pay|payment|collect|post)\b",
            q,
        ):
            return []
        topic, kind, ids, check = (
            "lease",
            "official",
            {"CA": "ca-deposit", "BJ": "bj-deposit"},
            _deposit,
        )
    elif _HOTEL.search(q) and _LIMIT.search(q):
        topic, kind, ids, check = (
            "travel",
            "example",
            {"HK": "hk-hotel", "BJ": "bj-hotel"},
            _hotel,
        )
    else:
        return []
    docs = [(n, h) for n, h in enumerate(hits, 1) if h.get("kind") == "document"]
    if (
        not docs
        or len({(h.get("doc_id"), h.get("scope"), h.get("topic")) for _, h in docs})
        != 1
    ):
        return []
    scope = docs[0][1].get("scope")
    if scope not in ids or docs[0][1].get("topic") != topic:
        return []
    rules = [
        (n, h)
        for n, h in enumerate(hits, 1)
        if h.get("id") == ids[scope]
        and h.get("kind") == kind
        and h.get("topic") == topic
        and h.get("scope") == scope
    ]
    if len(rules) != 1:
        return []
    index, row = rules[0]
    notices = check(
        [(n, normalize(h["text"])) for n, h in docs], normalize(row["text"]), scope, zh
    )
    for notice in notices:
        notice["sources"].append(index)
    return notices

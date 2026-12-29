"""Conservative routing for documents. Only the relevant field establishes scope."""

from __future__ import annotations

import re

from .bm25_retriever import normalize

_TOPICS = {
    "lease": (
        "住房租赁",
        r"租赁合同|租房合同|住房租赁|房屋租赁|租赁契约|房租|租约|租房|出租方|承租人|\blease\b|tenancy|rental agreement|security deposit",
    ),
    "api": (
        "API 文档",
        (
            r"(?<![a-z])api(?![a-z])|接口|endpoint|openapi|/v[12]/"
            r"|https?(?:/\d(?:\.\d)?)?\s*(?:请求|状态码|响应|错误|[1-5]\d\d\b|status|request|response|error)"
            r"|(?<![a-z])(?:get|post|put|patch|delete|head|options)\s+/"
        ),
    ),
    "handbook": (
        "员工手册",
        r"员工手册|人事政策|劳动合同|工作地点|职工手册|employee handbook|staff handbook|employment contract",
    ),
    "travel": (
        "差旅报销",
        r"差旅|出差|报销单|费用报销|expense (?:claim|report)|business travel|travel (?:policy|expense|reimbursement)",
    ),
    "warranty": ("产品保修", r"质保|保修|售后服务|warranty|guarantee card"),
}
_FIELDS = {
    "lease": (
        "房屋位置",
        (
            r"(?:出租|租赁|承租|所租|本)?(?:房屋|物业|房产|公寓|住宅|房源|租赁物|标的物|房子|租房|房屋租赁)"
            r"(?:的)?(?:所在地(?:址)?|地址|坐落(?:地址|于|在)?|座落于?|位置|位于|在|地点|所在城市)"
            r"|租赁地址|租房地址|出租位于|将(?:位于|坐落于)|租赁地点"
            r"|(?:rental |leased |rented )?(?:property|premises|dwelling|apartment|rental unit)\b"
            r"(?:\s+(?:is )?(?:address|location|located (?:in|at)|at|in))?"
            r"|address of (?:the )?(?:rental )?(?:property|premises)"
        ),
    ),
    "handbook": (
        "工作地点",
        r"工作(?:地点|城市|地|地址)|所属办公室|适用(?:地区|地点|分公司|办公室)|办公地点|work(?:place| location| site)|office location|based in",
    ),
    "travel": (
        "报销归属地",
        r"(?:费用|报销|成本|员工)?(?:归属|所属)(?:办公室|城市|地|分公司)|适用地区|工作地点|home office|billing office|expense office|cost cent(?:er|re)",
    ),
    "api": (
        "接口版本",
        r"(?:api|接口)\s*(?:版本号?|version)|当前版本|适用版本|target version",
    ),
    "warranty": (
        "保修方案",
        r"(?:保修|质保|服务)\s*(?:计划|方案|版本|类型|等级|套餐)|warranty (?:plan|tier|type)|coverage plan",
    ),
}
_GEO = {
    "CA": r"加州|加利福尼亚|洛杉矶|洛杉磯|旧金山|三藩市|圣迭戈|\b(?:california|ca|san francisco|los angeles|san diego|san jose)\b",
    "BJ": r"北京|\b(?:beijing|bj|peking)\b",
    "HK": r"香港|\b(?:hong\s*kong|hk|hksar)\b",
}
_SCOPES = {
    "lease": {"CA": _GEO["CA"], "BJ": _GEO["BJ"]},
    "api": {
        f"v{v}": rf"(?:api\s*|(?<![a-z0-9])v\s*|版本\s*|version\s*){v}(?![0-9])"
        for v in [1, 2]
    },
    "handbook": {"HK": _GEO["HK"], "BJ": _GEO["BJ"]},
    "travel": {"HK": _GEO["HK"], "BJ": _GEO["BJ"]},
    "warranty": {
        "standard": r"(?<![a-z])standard(?![a-z])|标准版|基础版",
        "plus": r"(?<![a-z])plus(?![a-z])|增强版|升级版",
    },
}
_SCOPE_LABELS = {
    "CA": "加州",
    "BJ": "北京",
    "HK": "香港",
    "standard": "Standard",
    "plus": "Plus",
}

# Stop extraction before unrelated parties or another address in the same line.
_BOUNDARY = re.compile(
    r"[\n;。!?]|(?=签署|签订|签约|租客|租户|房东|甲方|乙方|业主|出租人|承租人|出租方|承租方|"
    r"联系地址|通信地址|出差地点|目的地|出差地|\b(?:signed|executed|tenant|landlord|owner|destination|mailing)\b)"
)


def _matches(topic: str, value: str) -> set[str]:
    return {
        code for code, pattern in _SCOPES[topic].items() if re.search(pattern, value)
    }


def detect(text: str, title: str = "") -> dict:
    """Identify a subject before examining relevant scope markers.

    For legal/HR lookups a random city in the file is never enough. If a
    location field exists but has no supported jurisdiction, do not fall back
    to the filename (e.g., Beijing signatory on an out-of-region lease).
    """
    body = normalize(text)
    heading = normalize(title) + "\n" + body[:160]
    weights = {}
    for name, (_, pattern) in _TOPICS.items():
        matches = len(re.findall(pattern, body))
        weight = 4 * bool(re.search(pattern, heading)) + min(matches, 3)
        if re.search(_FIELDS[name][1], body) and (
            weight
            or name == "lease"
            and re.search(
                r"房屋(?:地址|坐落|位于)|租赁物|租赁地址|房子(?:位于|在)|\bpremises:|rental property|property address",
                body,
            )
        ):
            weight += 3
        weights[name] = weight
    topic = max(weights, key=weights.get)
    if not weights[topic] or list(weights.values()).count(weights[topic]) > 1:
        return {
            "topic": "general",
            "scope": "",
            "reason": "未识别出单一文档类型，请手动选择适用的知识库。",
        }

    kind = _TOPICS[topic][0]
    label, pattern = _FIELDS[topic]
    codes = set()
    fields = re.finditer(pattern, body)
    found = False
    for field in fields:
        found = True
        raw = body[field.end() : field.end() + 110].lstrip(" \t:|#-*_\n")
        segment = _BOUNDARY.split(raw, maxsplit=1)[0]
        if topic == "api" and segment[:1] in ("1", "2"):
            segment = "v" + segment
        if topic == "warranty" and segment.startswith("标准"):
            codes.add("standard")
        codes.update(_matches(topic, segment))
    if not found:
        if topic in {"api", "warranty"}:
            codes = _matches(topic, heading + "\n" + body)
        elif topic == "lease":
            # A scoped title or an unlabelled address immediately associated
            # with the rental is usable. An isolated place name is not.
            for match in re.finditer(
                r"(?:北京市?|加州|加利福尼亚州?|california|beijing)\s*(?:住宅|住房|房屋|公寓|residential )?(?:租约|租赁合同|租房合同|lease|rental agreement)",
                heading,
            ):
                codes.update(_matches(topic, match.group()))
        else:
            for match in re.finditer(
                r"(?:北京市?|香港|beijing|hong kong)\s*(?:办公室|分公司|office)?\s*(?:员工手册|差旅|报销|employee handbook|travel policy)",
                heading,
            ):
                codes.update(_matches(topic, match.group()))
    if len(codes) == 1:
        scope = codes.pop()
        reason = f"{kind} · 根据{label}识别为{_SCOPE_LABELS.get(scope, scope)}。"
    else:
        scope = ""
        detail = "存在冲突" if codes else "缺失或未覆盖"
        if topic == "api":
            reason = f"{kind} · {label}{detail}，仅匹配通用标准，请确认具体版本。"
        else:
            reason = f"{kind} · {label}{detail}，请确认范围后再匹配资料。"
    return {"topic": topic, "scope": scope, "reason": reason}

"""No model or network access is needed to check the reading safeguards."""

import json

import pytest
from app.services import answers


@pytest.fixture
def local(monkeypatch):
    monkeypatch.setattr(
        answers,
        "providers",
        lambda: {"local": {"enabled": True, "name": "mock"}, "extract": {"enabled": True}},
    )
    monkeypatch.setattr(answers, "_cloud", lambda *args: pytest.fail("unexpected cloud call"))

    def install(reply):
        def run(body, **options):
            if "clause" in json.loads(body):
                assert options["schema"] == answers.ClauseExplanation
                assert options["system"] == answers.CLAUSE_SYSTEM
            return json.dumps(reply, ensure_ascii=False), 12, 10

        monkeypatch.setattr(answers, "_local", run)

    return install


CLAUSE = "从交还住房后 3 个工作日内退还剩余押金。"
VALID = {
    "quote": CLAUSE,
    "plain": "交还房子后，剩下的押金会在3个工作日内退回。",
    "action": "交房时怎么确认还有多少押金要退？",
}


def test_local_reading_only_uses_the_selected_text(local):
    local(VALID)
    assert answers.explain_clause(CLAUSE, "lease") == {
        "plain": VALID["plain"],
        "action": VALID["action"],
    }


@pytest.mark.parametrize(
    ("field", "text"),
    [
        ("quote", "这段话和原文没有关系。"),
        ("plain", "交房后3天就能退。"),
        ("plain", "交房后七个工作日内退。"),
        ("plain", "这份合同无效。"),
        ("plain", "去 https://example.test 办理。"),
        ("action", "我能拿回5000元吗？"),
        ("action", "先向指定账户转钱。"),
    ],
)
def test_unsupported_explanation_falls_back(local, field, text):
    local({**VALID, field: text})
    assert answers.explain_clause(CLAUSE, "lease", "是不是5000元？") is None


def test_local_failure_never_falls_back_to_the_cloud(monkeypatch, local):
    def unavailable(*args, **kwargs):
        raise RuntimeError("local engine unavailable")

    monkeypatch.setattr(answers, "_local", unavailable)
    assert answers.explain_clause(CLAUSE, "lease") is None
    monkeypatch.setattr(answers, "providers", lambda: {"local": {"enabled": False}})
    monkeypatch.setattr(answers, "_local", lambda *args, **kwargs: pytest.fail("no local model"))
    assert answers.explain_clause(CLAUSE, "lease") is None


def row(kind, text, title="条款"):
    return {"kind": kind, "text": text, "title": title, "scope": ""}


def test_cannot_choose_a_blank_or_apply_an_enterprise_rule_to_all_landlords(local):
    rows = [
        row("document", "剩余押金应在交还房屋后【3】【 】个工作日内退还。"),
        row("official", "住房租赁企业应在交房后3个工作日内返还剩余押金。"),
    ]
    supported = [
        {"source": 1, "text": "这份合同的退还时间还没选定。"},
        {"source": 2, "text": "如果出租方是住房租赁企业，交房后3个工作日内应退还剩余押金。"},
    ]
    local(
        {
            "claims": [
                {"source": 1, "text": "交房后3个工作日内应当退还剩余押金。"},
                {"source": 2, "text": "房东都要在3个工作日内退还押金。"},
                *supported,
            ]
        }
    )
    claims, call = answers.generate("local", "押金何时退？", "", rows)
    assert claims == supported
    assert call["rejected"] == 2


def test_explicit_evidence_requests_respect_the_original_indices(local):
    rows = [
        row("official", "参考资料"),
        row("document", "写在合同里的话"),
        row("web", "无关网页", "Other"),
        row("web", "中文网页原文", "Status reference | Example"),
    ]
    assert answers.generate("extract", "只按这份合同说明", "", rows)[0] == [
        {"source": 2, "text": "写在合同里的话"}
    ]
    assert answers.generate("extract", "仅从知识库查询", "", rows)[0] == [
        {"source": 1, "text": "参考资料"}
    ]
    request = "请只引用 Example 中文网页原文。"
    assert answers.generate("local", request, "", rows[:3]) == ([], None)
    valid = {"source": 4, "text": "中文网页原文"}
    local({"claims": [valid, {"source": 2, "text": "写在合同里的话"}]})
    claims, call = answers.generate("local", request, "", rows)
    assert claims == [valid] and call["rejected"] == 1


def test_deposit_refund_does_not_promote_remaining_balance_to_a_full_refund(local):
    rows = [row("document", "租客入住时先交押金。租客交还房屋后，退还剩余押金。")]
    local(
        {
            "claims": [
                {"source": 1, "text": "租客交房后会退还押金。"},
                {"source": 1, "text": "押金可以全额退还。"},
                {"source": 1, "text": "先交押金。"},
            ]
        }
    )
    claims, call = answers.generate("local", "交房时押金全退吗？", "", rows)
    assert claims == [
        {"source": 1, "text": "租客交房后会退还剩余押金。"},
        {"source": 1, "text": "先交押金。"},
    ]
    assert call["rejected"] == 1


def test_unfilled_options_are_not_silently_selected(monkeypatch, local):
    text = "租赁期内，下列费用中： 由承租人承担，其他由出租人承担。【水费】【电费】"

    def run(body, **options):
        assert options["system"] == answers.OPEN_FIELDS_SYSTEM
        assert json.loads(body)["unconfirmed"]
        return (
            json.dumps(
                {
                    "quote": text,
                    "plain": "水电费要由租客承担，其余费用还没填。",
                    "action": "还有哪些费用？",
                }
            ),
            10,
            20,
        )

    monkeypatch.setattr(answers, "_local", run)
    assert answers.explain_clause(text, "lease") is None


def test_lease_questions_cannot_turn_a_day_of_the_month_into_a_duration(local):
    item = {**row("document", "每月5日付租，交房后3个工作日内退还剩余押金。"), "topic": "lease"}
    valid = {"source": 1, "text": "每月5号交租。"}
    local(
        {
            "claims": [
                valid,
                {"source": 1, "text": "5天内交租。"},
                {"source": 1, "text": "押金3天内退回。"},
            ]
        }
    )
    claims, call = answers.generate("local", "怎么交房租？", "", [item])
    assert claims == [valid] and call["rejected"] == 2


def test_comparison_preserves_the_balance_even_when_rent_is_refunded_too(local):
    item = row(
        "official", "住房租赁企业应在交还住房后 3 个工作日内退还扣抵费用后的押金及租金余额。"
    )
    text = "住房租赁企业应在交还住房后3个工作日内退还押金。"
    local({"claims": [{"source": 1, "text": "当地规定押金要等多久？" + text}]})
    claims, _ = answers.generate("local", "押金要等多久？", "", [item])
    assert [c["text"] for c in claims] == [text.replace("退还押金", "退还剩余押金")]


@pytest.mark.parametrize(
    "query,scope",
    [
        ("只看这份合同，房租多少？", "document"),
        ("只看这份租赁合同，房东允许租客养猫吗？", "document"),
        ("只用这份 PDF 核对空白项。", "document"),
        ("僅根據這份住房租賃合同，房租多少？", "document"),
        ("Only use this rental agreement.", "document"),
        ("Only look at the lease.", "document"),
        ("只根据原文回答。", "document"),
        ("只按文件，哪天能拿钥匙？", "document"),
        ("不要查网络只看合同", "document"),
        ("僅根據這份租約解釋一下。", "document"),
        ("Only use this document to answer my question.", "document"),
        ("Use only my uploaded lease.", "document"),
        ("Based solely on the attached file, what do I owe?", "document"),
        ("Read the agreement only.", "document"),
        ("Only use this document and do not search the web.", "document"),
        ("Only use this document and explain what the contract says.", "document"),
        ("只看这份合同，再说明一下合同里的期限。", "document"),
        ("只查本地知识库", "knowledge"),
        ("Only cite the knowledge base.", "knowledge"),
        ("仅使用中文网页", "web"),
        ("Please only use the web.", "web"),
        ("请只引用 Example 中文网页原文", "web"),
        ("单独说说合同和当地规定有什么区别。", None),
        ("请只看合同和知识库，分开说。", None),
        ("只看知识库和原文。", None),
        ("只根据合同，也参考当地规定。", None),
        ("不要只看合同，还要核对网上资料。", None),
        ("不要查网络", None),
        ("Use only the agreement and the knowledge base.", None),
        ("Do not only use this document.", None),
    ],
)
def test_single_source_scope(query, scope):
    assert answers.explicit_scope(query) == scope


def test_filter_preserves_identity_and_separates_kb_from_search_results():
    rows = [
        row("document", "正文"),
        row("official", "内置官网摘要"),
        row("personal", "上传的参考资料"),
        row("example", "示例资料"),
        row("web", "官网原文", "Info | Example"),
        row("web", "English article", "Info | Example"),
    ]
    limited = answers.allowed_sources("仅参考知识库", rows)
    assert limited == rows[1:4]
    assert all(a is b for a, b in zip(limited, rows[1:4]))
    assert answers.allowed_sources("只看这份合同", rows) == [rows[0]]
    assert answers.allowed_sources("只引用 Example 中文网页", rows) == [rows[4]]
    assert answers.allowed_sources("只引用网页", rows) == rows[4:]
    assert answers.allowed_sources("请比较两者", rows) == rows
    assert answers.allowed_sources("只引用网页", rows[:4]) == []


def test_deposit_payment_and_refund_deadlines_cannot_be_swapped(local):
    rows = [
        row("document", "租客应当在 年 月 日之前向房东支付押金。"),
        row("document", "交房后【 】个工作日内退还押金。"),
    ]
    payment = {"source": 1, "text": "押金支付日期没填，无法确定具体时间。"}
    refund = {"source": 2, "text": "返还押金的天数没填。"}
    local({"claims": [payment, refund]})
    assert answers.generate("local", "押金什么时候退还？", "", rows)[0] == [refund]
    assert answers.generate("local", "押金怎么交？", "", rows)[0] == [payment]
    assert answers.generate("local", "押金交多少，怎样退？", "", rows)[0] == [payment, refund]


def test_placeholder_is_not_a_promised_refund_deadline(local):
    text = (
        "押金除用于抵扣应付费用外，剩余部分应在自房屋交还之日起【3】【 】个工作日内如数返还承租人。"
    )
    vague = "押金剩余部分应在自房屋交还之日起（数值未选定）个工作日内如数返还承租人。"
    local({"claims": [dict(source=1, text=vague)]})
    claims, _ = answers.generate("local", "押金几天退？", "", [row("document", text)])
    assert "还看不出" in claims[0]["text"] and "剩余押金" in claims[0]["text"]
    assert "交还房子" in claims[0]["text"] and "3" not in claims[0]["text"]
    agreed = "交还房屋后3个工作日内退还剩余押金。"
    local({"claims": [dict(source=1, text=agreed)]})
    claims, _ = answers.generate("local", "要等几天？", "", [row("document", agreed)])
    assert claims[0]["text"] == agreed


def test_sample_footer_cannot_stand_in_for_a_substantive_answer(local):
    notices = [row("document", "虚构合同，仅供演示。")]
    model_reply = {"text": "这份文件写的是：虚构合同，仅供演示。", "source": 1}
    local({"claims": [model_reply]})
    rows = notices + [row("document", "仅作住宅使用。")]
    assert answers.generate("local", "房东允许租客养猫吗？", "", rows)[0] == []
    assert answers.generate("extract", "养猫", "", notices) == ([], None)
    assert answers.generate("local", "这是虚构合同吗？", "", rows)[0] == [model_reply]

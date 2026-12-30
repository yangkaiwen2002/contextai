"""A first reading must remain useful offline and keep its evidence recoverable."""

import json

import pytest
from app.library import examples
from app.services.reading import build_reading


def read(*pages, topic="lease", scope=""):
    doc = dict(topic=topic, scope=scope, pages=pages, title="upload.pdf")
    reading = build_reading(doc)
    assert reading == build_reading(doc)
    assert reading["summary"] and reading["title"]
    for point in reading["points"]:
        assert point["title"] and point["plain"] and point["action"]
        assert point["ask"].endswith("？")
        assert point["status"] in {"open", "check", "stated"}
        assert point["brief"].endswith("。") and len(point["brief"]) <= 30
        assert 1 <= len(point["quotes"]) <= 3
        for q in point["quotes"]:
            assert 1 <= q["page"] <= len(pages)
            assert q["text"] and q["text"] in pages[q["page"] - 1]
    return reading


def card(result, term):
    return next(p for p in result["points"] if term in p["title"])


def test_realistic_empty_fields_are_not_promises():
    r = read(
        "租房合同（示范文本）\n住房租赁企业应当在交房后三个工作日内退还剩余押金。",
        "",
        "租 金 标 准：人民币 元/【月】【季】。\n押 金：人民币 元。"
        "押金剩余部分应在自房屋交还之日起【3】【 】个工作日内如数返还。",
        "双方届满前【 】日协商续约。出租人不再继续出租住房的，应当至少提前 45 日书面通知承租人。",
        "除本合同第六条约定情形外，承租人需提前退租的，应提前【 】日书面通知对方，按月租金的【 】%支付违约金。",
        scope="BJ",
    )
    assert "示范" in r["summary"]
    assert "空" in card(r, "押金")["plain"] and "交还" in card(r, "押金")["plain"]
    assert {q["page"] for q in card(r, "押金")["quotes"]} == {3}
    assert "3" not in card(r, "押金")["plain"] and "三" not in card(r, "押金")["plain"]
    assert "45" in card(r, "到期")["plain"] and "出租方" in card(r, "到期")["plain"]
    assert "45" not in card(r, "提前")["plain"] and "第六条" in card(r, "提前")["plain"]
    assert any("2" in comment for comment in r["review"])
    assert card(r, "押金")["status"] == "open" and "3" not in card(r, "押金")["brief"]
    assert "45" not in card(r, "提前")["brief"]
    renewal = card(r, "到期")
    assert renewal["status"] == "open" and "45" in renewal["brief"]
    assert "出租方" in renewal["brief"] and "未填" in renewal["brief"]


def test_actual_lease_keeps_timing_negation_and_conditions():
    r = read(
        "月租 5,600 元，按季支付。押金 3,900 元。",
        "提前退租，押金不退。退租须结清水电费。报修后 7 天内维修。",
        "每逾期一天，按月租金的 1% 支付违约金。",
    )
    assert "5,600" in card(r, "房租")["plain"]
    assert "3,900" in card(r, "押金")["plain"]
    assert "不退" in card(r, "提前")["plain"]
    assert "1%" in card(r, "赔多少")["plain"]
    assert "7" in card(r, "谁来修")["plain"]
    assert "水电费" in card(r, "水电")["plain"]
    assert "1%" not in card(r, "房租")["plain"]


def test_deposit_and_rent_can_share_one_clause():
    r = read("房租每月3200元，押金为6000元。")
    assert "3200" in card(r, "房租")["plain"]
    assert "6000" in card(r, "押金")["plain"]


def test_unknown_or_incomplete_content_never_imports_defaults():
    r = read("出租方未按约定时间交房的，应支付违约金。")
    assert "房租" in "".join(r["review"])
    assert not any(p["title"].startswith("房租") for p in r["points"])
    assert not read(" ", topic="general")["points"]
    study = read("其中三篇研究缺少产品名称。", topic="general")
    assert "票据" not in json.dumps(study, ensure_ascii=False)


@pytest.mark.parametrize(
    "topic,body,expected",
    [
        ("general", "物业通知。明早八点开始停水，下午两点恢复供应。", "停水"),
        ("general", "请在 5 月 12 日前提交报名表。请携带身份证原件。", "12 日"),
        ("general", "可在扣款前取消自动续费。", "自动续费"),
        ("handbook", "试用期为六个月。转正后月薪 21000 港元。", "21000"),
        ("travel", "住宿费仅限每晚 900 元。请提交酒店结账单。", "900"),
        ("warranty", "签收日期：2026 年 12 月 8 日\n订单编号：SECRET\n保修期为 18 个月。", "18"),
        ("lease", "Rent is $1,890 per month. The security deposit is $2,000.", "$1,890"),
    ],
)
def test_other_life_documents(topic, body, expected):
    r = read(body, topic=topic)
    assert expected in "".join(p["plain"] for p in r["points"])
    assert "SECRET" not in json.dumps(r)


def test_catalog_examples_are_read_offline_without_losing_sources():
    for example in examples():
        r = read(example["text"], topic=example["topic"], scope=example["scope"])
        if example["topic"] in ("travel", "warranty", "lease", "handbook"):
            assert len(r["points"]) >= 2


def test_rent_and_exit_phrased_in_reverse_order():
    r = read("押金两个月租金。退租需提前一个月书面通知房东。逾期每天收取十元。")
    assert "两个月" in card(r, "押金")["plain"]
    assert "提前一个月" in card(r, "提前")["plain"]
    assert "十元" in card(r, "赔多少")["plain"]


def test_handbook_has_its_own_work_and_notice_terms():
    r = read("每日工作八小时。每周休息两天。辞职需提前三周通知主管。", topic="handbook")
    assert "八小时" in card(r, "上班")["plain"]
    assert "三周" in card(r, "离职")["plain"]


def test_notice_separates_the_title_and_restoration_time():
    notice = next(r for r in examples() if r["id"] == "service-notice")
    text = read(notice["text"], topic="general")["points"][0]["plain"]
    assert chr(92) + "n" not in text and "1 号楼" in text and "下午 3 点" in text


@pytest.mark.parametrize(
    ("topic", "source", "key", "status", "details"),
    [
        ("lease", "月租金为6,340元，按季支付。", "rent", "stated", ["6,340元", "按季"]),
        ("lease", "租金另议。押金金额待定。", "deposit", "check", ["确认"]),
        ("lease", "押金金额为____元，交房后【3】【 】日退。", "deposit", "open", ["待确认"]),
        ("lease", "提前退租时，押金不予退还。", "exit", "stated", ["提前退租", "不予退还"]),
        ("lease", "押金为 1 200 元。", "deposit", "check", ["确认"]),
        (
            "handbook",
            "试用期为三个月。转正后月薪为23,000港元。",
            "pay",
            "stated",
            ["转正后", "23,000港元", "三个月"],
        ),
        ("handbook", "员工离职须提前两周通知经理。", "resign", "stated", ["两周", "通知经理"]),
        (
            "general",
            "因管道维修，8号楼将于9月10日早上7点停水。预计当天上午8点恢复供水。",
            "notice",
            "stated",
            ["8号楼", "9月10日", "7点", "预计", "8点"],
        ),
        ("general", "请于3月6日下午四点前提交申请。", "deadline", "stated", ["3月6日", "四点前"]),
        ("general", "物业费每月300元。", "fee", "stated", ["每月300元"]),
        (
            "general",
            "服务将自动续费。取消须提前48小时申请。",
            "refund",
            "stated",
            ["自动续费", "48小时"],
        ),
        (
            "travel",
            "住宿限额为每晚800港元。超出部分不予报销。",
            "expense",
            "stated",
            ["每晚800港元", "不予报销"],
        ),
        ("warranty", "签收日期：2026年2月3日。", "warranty", "check", ["2026年2月3日", "待确认"]),
        ("warranty", "产品自签收之日起保修18个月。", "warranty", "stated", ["签收", "18个月"]),
        ("warranty", "进水不在保修范围。", "coverage", "stated", ["不在保修范围"]),
        ("general", "社区公告，服务中心联系方式见附件。", "general", "check", ["确认"]),
    ],
)
def test_brief_reports_only_supported_conditions(topic, source, key, status, details):
    points = read(source, topic=topic)["points"]
    item = next(p for p in points if p["key"] == key)
    assert item["status"] == status
    assert all(v in item["brief"] for v in details)
    if status != "stated":
        assert "1200" not in item["brief"] and "3日退" not in item["brief"]


def test_deposit_preserves_start_and_business_days():
    point = card(
        read(
            "承租方交付押金 4,200 元，存入押金托管账户。合同期满或解除后，出租方在承租人返还住房后 7 个工作日内退还剩余押金。"
        ),
        "押金",
    )
    assert all(part in point["brief"] for part in ["4,200元", "交房后", "7个工作日内", "余款"])


def test_prices_keep_own_sources_and_do_not_cross_pages():
    first = "甲公司首年总价12,000港元，含首次上门安装服务。"
    second = "乙公司首年总价16,000港元，含三次上门安装服务。"
    point = read(first + second, topic="general")["points"][0]
    assert point["status"] == "stated"
    assert "甲公司12,000港元" in point["brief"] and "乙公司16,000港元" in point["brief"]
    assert len(point["quotes"]) == 2
    for pages in ([first, second], [first + second.replace("首年", "每月")]):
        assert read(*pages, topic="general")["points"][0]["status"] == "check"


def test_notice_actions_keep_preparation_and_conditional_contact():
    notice = next(row for row in examples() if row["id"] == "service-notice")
    point = read(notice["text"], topic="general")["points"][0]
    assert "请提前储备生活用水。" in point["action"]
    assert "若复水后仍然没有水，请联系小区物业服务台。" in point["action"]
    assert any(point["action"] in q["text"] for q in point["quotes"])
    assert "预计" in point["brief"] and "下午3点" in point["brief"]


def test_actions_come_from_this_notice_only():
    text = "北区周一上午停电。请提前给手机充电。若复电后仍有故障，请致电北区维修中心。"
    point = read(text, "若投递失败，请联系快递员。", topic="general")["points"][0]
    assert point["action"] == "请提前给手机充电。若复电后仍有故障，请致电北区维修中心。"
    assert all(q["page"] == 1 for q in point["quotes"])
    point = read("周一上午停水。\n\n## 其他事项\n请联系快递员。", topic="general")["points"][0]
    assert not any(word in point["action"] for word in ("储备", "物业", "快递", "联系"))


@pytest.mark.parametrize(
    ("doc_id", "fact", "action"),
    [
        ("service-notice", "预计下午3点恢复供水", "储备生活用水"),
        ("lease-bj", "3个工作日内退余款", "付款后保留凭证"),
        ("travel-hk", "暂缺酒店结账单", "向酒店补要"),
        ("warranty-plus", "检测还没结束", "购买凭证"),
    ],
)
def test_overview_leads_with_the_document_facts_and_an_action(doc_id, fact, action):
    doc = next(row for row in examples() if row["id"] == doc_id)
    reading = read(doc["text"], topic=doc["topic"])
    assert fact in reading["summary"] and action in reading["next_step"]
    assert all(p["answer"] and p["action"] for p in reading["points"])

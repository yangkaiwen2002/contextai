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

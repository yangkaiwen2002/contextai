"""The comparison layer only fires for comparable values and attributable rules."""

import pytest
from app.library import examples, references
from app.services.comparison import compare
from app.services.documents import passages


def fixture(doc_id, reference):
    doc = next(e for e in examples() if e["id"] == doc_id)
    rule = next(r for r in references() if r["id"] == reference)
    return doc["questions"][0], [rule, *passages({**doc, "pages": [doc["text"]]})]


def test_california_exposes_both_deadlines_in_question_language():
    q, hits = fixture("lease-ca", "ca-deposit")
    [result] = compare(q, hits)
    assert result["sources"] == [3, 1]
    assert "30 days" in result["text"] and "21 calendar days" in result["text"]
    assert "more time" in result["text"]
    hits[2]["text"] = "个人租约约定搬离后 19 天内退还剩余押金。"
    [result] = compare("退房后押金什么时候能拿回？", hits)
    assert "19 天" in result["text"] and "21 个自然日" in result["text"]
    assert "更长" not in result["text"]


@pytest.mark.parametrize(
    "clause",
    [
        "Within 60 days after move-out the tenant must pay rent.",
        "The security deposit will be returned 23 business days after move-out.",
        "The owner will not return the deposit 12 days after move-out.",
        "The owner will return the balance 30 days after move-out.",
        "The owner will return the deposit 12 days after the landlord gets receipts.",
        "The owner will return the deposit 12 days after move-out or in 30 days.",
        "The owner will return the deposit 10 to 20 days after move-out.",
        "The owner may return the deposit 12 days after move-out.",
        "租客退房后 10 至 20 天内退还押金。",
        "Commercial lease. The owner will return the deposit 30 days after move-out.",
        "退房后不会返还押金。另有 30 天支付租金。",
    ],
)
def test_ambiguous_or_unrelated_periods(clause):
    q, hits = fixture("lease-ca", "ca-deposit")
    hits[2]["text"] = clause
    assert compare(q, hits) == []


def test_beijing_uses_enterprise_identity_and_same_time_units():
    q, hits = fixture("lease-bj", "bj-deposit")
    [result] = compare(q, hits)
    assert "企业" in result["text"]
    assert result["sources"] == [3, 2, 1]
    hits[2]["text"] = "搬离后 7 个工作日内退还押金。"
    [result] = compare("When is the deposit due back?", hits)
    assert "7 business days" in result["text"] and "3 business days" in result["text"]
    hits[2]["text"] = "搬离后 7 天内退还押金。"
    assert compare(q, hits) == []


@pytest.mark.parametrize(
    "header",
    [
        "",
        "出租人：张女士",
        "个人房东委托中介。中介：住房租赁公司",
        "出租方：自然人，代签机构为住房租赁公司",
        "出租方：个人，甲方委托住房租赁企业",
    ],
)
def test_beijing_does_not_infer_enterprise_from_location(header):
    q, hits = fixture("lease-bj", "bj-deposit")
    hits[1]["text"] = header
    assert compare(q, hits) == []


def test_scope_and_provenance_must_match():
    q, hits = fixture("lease-ca", "bj-deposit")
    assert compare(q, hits) == []
    q, hits = fixture("lease-ca", "ca-deposit")
    assert compare(q, hits[1:]) == []
    assert compare(q, [hits[0]]) == []
    assert compare(q, hits + [dict(hits[1], doc_id="unrelated")]) == []
    hits[0]["kind"] = "web"
    assert compare(q, hits) == []


def test_office_not_destination_and_no_conversion():
    q, bj = fixture("travel-bj", "bj-hotel")
    _, hk = fixture("travel-hk", "hk-hotel")
    [result] = compare(q, bj)
    assert result["sources"] == [3, 1]
    assert (
        "850" in result["text"]
        and "800" in result["text"]
        and "，超出" in result["text"]
    )
    assert "未超出" in compare(q, hk)[0]["text"]
    assert compare(q, [hk[0], *bj[1:]]) == []
    bj[2]["text"] = "共 1 晚。酒店含税房费折合 800.01 元人民币。"
    assert "above" in compare("Is my hotel charge above the cap?", bj)[0]["text"]
    bj[2]["text"] = "共 1 晚。酒店含税房费折合 800 元人民币。"
    assert "within" in compare("Is my hotel charge above the cap?", bj)[0]["text"]


@pytest.mark.parametrize(
    "statement",
    [
        "共 1 晚。酒店含税房费折合 900 元人民币。",
        "共 2 晚。酒店含税房费折合 900 港元。",
        "酒店含税房费折合 900 港元。",
        "共 1 晚。酒店税前房费折合 900 港元。",
        "共 1 晚，2 人。酒店含税房费折合 900 港元。",
        "共 1 晚。酒店含税房费折合 900 港元。酒店含税房费折合 600 港元。",
    ],
)
def test_incomparable_hotel_costs(statement):
    q, hits = fixture("travel-hk", "hk-hotel")
    hits[2]["text"] = statement
    assert compare(q, hits) == []


def test_unrelated_question_never_triggers_notice():
    _, lease = fixture("lease-ca", "ca-deposit")
    _, travel = fixture("travel-bj", "bj-hotel")
    for question in [
        "When do I pay my security deposit?",
        "Do they allow pets?",
        "押金可扣款吗？",
    ]:
        assert compare(question, lease) == []
    assert compare("酒店需要提交哪些凭证？", travel) == []

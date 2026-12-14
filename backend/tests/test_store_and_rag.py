import pytest

from app import rag, store


def test_refund_rules():
    assert store.refund_check("INV-1001")["needs_approval"] is False  # ₹4,999
    assert store.refund_check("INV-1002")["needs_approval"] is True  # ₹48,000
    old = store.refund_check("INV-1003")
    assert old["allowed"] is False and "days old" in old["reason"]
    assert store.refund_check("INV-9999")["allowed"] is False


def test_ticket_validation():
    t = store.create_ticket("c001", "Dashboard not loading", "P2")
    assert t["customer_id"] == "C001" and t["status"] == "open"
    with pytest.raises(ValueError):
        store.create_ticket("C001", "x", "P9")
    with pytest.raises(ValueError):
        store.create_ticket("C999", "x")


@pytest.mark.parametrize(
    "question,expected_file",
    [
        ("How long do refunds take to reach the card?", "refund-policy.md"),
        ("What is the first response time for a P1 outage?", "support-sla.md"),
        ("How much does the Growth plan cost per month?", "plans.md"),
    ],
)
def test_retrieval_finds_right_doc(question, expected_file):
    hits = rag.retrieve(question)
    assert hits[0].file == expected_file


def test_answer_has_sources_and_refuses_off_topic():
    res = rag.answer("Do refunds above 5000 need approval?")
    assert res["sources"] and res["sources"][0]["file"] == "refund-policy.md"
    assert "approval" in res["answer"].lower()
    off = rag.answer("zxqv blorp")
    assert off["sources"] == []

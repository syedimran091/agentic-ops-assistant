from langchain_core.messages import HumanMessage
from langgraph.types import Command

from app import store
from app.graph import build_graph, pending_interrupt


def _run(graph, tid, text):
    cfg = {"configurable": {"thread_id": tid}}
    return graph.invoke({"messages": [HumanMessage(text)]}, cfg), cfg


def test_routes_policy_question_to_rag():
    out, _ = _run(build_graph(), "t1", "What are support hours?")
    assert out["intent"] == "policy"
    assert "support-sla.md" in out["messages"][-1].content


def test_ops_lookup_and_ticket():
    out, _ = _run(build_graph(), "t2", "Customer C001 says export is broken, open a ticket P2")
    assert out["intent"] == "ops"
    assert "Kirana AI" in out["messages"][-1].content
    assert store.list_tickets("open")[0]["priority"] == "P2"


def test_small_refund_goes_straight_through():
    out, _ = _run(build_graph(), "t3", "Please issue a refund for INV-1001")
    assert out["intent"] == "refund"
    assert store.get_invoice("INV-1001")["status"] == "refunded"


def test_large_refund_pauses_for_human_then_resumes():
    g = build_graph()
    _, cfg = _run(g, "t4", "Please issue a refund for INV-1002")
    pending = pending_interrupt(g.get_state(cfg))
    assert pending["invoice_id"] == "INV-1002" and pending["amount"] == 48000
    assert store.get_invoice("INV-1002")["status"] == "paid", "no money moves before approval"

    out = g.invoke(Command(resume={"approved": True, "approver": "priya"}), cfg)
    assert "Approved by priya" in out["messages"][-1].content
    assert store.get_invoice("INV-1002")["status"] == "refunded"


def test_declined_refund_changes_nothing():
    g = build_graph()
    _, cfg = _run(g, "t5", "Please issue a refund for INV-1002")
    out = g.invoke(Command(resume={"approved": False, "approver": "priya"}), cfg)
    assert "declined" in out["messages"][-1].content
    assert store.get_invoice("INV-1002")["status"] == "paid"


def test_expired_invoice_is_refused():
    out, _ = _run(build_graph(), "t6", "Please issue a refund for INV-1003")
    assert "Can't refund" in out["messages"][-1].content

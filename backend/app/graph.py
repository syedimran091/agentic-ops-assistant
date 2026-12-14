"""The LangGraph workflow.

    route ──► policy   (LlamaIndex RAG over docs, cited)
          ├─► ops      (ReAct agent with customer/invoice/ticket tools)
          ├─► refund   (policy check -> human approval via interrupt() above the limit)
          └─► research (CrewAI crew, only when an LLM is configured)

Refunds are deliberately not a free-form tool call: the graph decides when a
human must approve, so a prompt injection can't talk the model into paying out.
"""

import json
import re
from typing import Annotated, Literal, TypedDict

from langchain_core.messages import AIMessage, AnyMessage, HumanMessage
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.types import interrupt
from pydantic import BaseModel

from app import rag, store
from app.llm import get_chat_model
from app.tools import OPS_TOOLS

Intent = Literal["policy", "ops", "refund", "research"]
INVOICE_RE = re.compile(r"\bINV-\d{4}\b", re.I)
CUSTOMER_RE = re.compile(r"\bC\d{3}\b", re.I)


class State(TypedDict, total=False):
    messages: Annotated[list[AnyMessage], add_messages]
    intent: Intent
    sources: list[dict]


class Route(BaseModel):
    intent: Intent


def _last_user_text(state: State) -> str:
    for m in reversed(state["messages"]):
        if isinstance(m, HumanMessage):
            return m.content if isinstance(m.content, str) else str(m.content)
    return ""


# ---------------- nodes ----------------


def route(state: State) -> State:
    text = _last_user_text(state)
    llm = get_chat_model()
    if llm is not None:
        r = llm.with_structured_output(Route).invoke(
            "Classify the support request.\n"
            "policy = question about plans, SLAs, refund rules\n"
            "ops = look up customers/invoices or open a ticket\n"
            "refund = user wants a refund issued for an invoice\n"
            "research = research a company or market\n\n"
            f"Request: {text}"
        )
        return {"intent": r.intent}
    t = text.lower()
    if "refund" in t and INVOICE_RE.search(text) and re.search(r"\b(issue|process|give|want|need|please)\b", t):
        return {"intent": "refund"}
    if INVOICE_RE.search(text) or CUSTOMER_RE.search(text) or re.search(r"\b(ticket|invoice|customer)\b", t):
        return {"intent": "ops"}
    if re.search(r"\b(research|competitor|market)\b", t):
        return {"intent": "research"}
    return {"intent": "policy"}


def policy(state: State) -> State:
    res = rag.answer(_last_user_text(state))
    cites = "".join(f"\n- {s['file']}" for s in res["sources"])
    return {
        "messages": [AIMessage(res["answer"] + (f"\n\nSources:{cites}" if cites else ""))],
        "sources": res["sources"],
    }


def ops(state: State) -> State:
    llm = get_chat_model()
    if llm is not None:
        from langgraph.prebuilt import create_react_agent

        agent = create_react_agent(
            llm, OPS_TOOLS, prompt="You are a careful support ops assistant. Use tools; never invent ids or amounts."
        )
        out = agent.invoke({"messages": state["messages"]})
        return {"messages": [out["messages"][-1]]}

    # offline fallback: resolve ids in the message directly
    text = _last_user_text(state)
    parts = []
    for cid in {m.upper() for m in CUSTOMER_RE.findall(text)}:
        cust = store.get_customer(cid)
        if not cust:
            parts.append(f"No customer {cid}.")
            continue
        invs = store.list_invoices(cid)
        lines = ", ".join(f"{i['id']} ₹{i['amount']:,} ({i['status']})" for i in invs) or "no invoices"
        parts.append(f"{cust['name']} ({cid}, {cust['plan']}): {lines}.")
        if "ticket" in text.lower():
            prio = (re.search(r"\bP[123]\b", text) or [None])[0] or "P3"
            t = store.create_ticket(cid, text[:120], prio)
            parts.append(f"Opened ticket #{t['id']} ({t['priority']}).")
    for iid in {m.upper() for m in INVOICE_RE.findall(text)}:
        inv = store.get_invoice(iid)
        parts.append(f"{iid}: ₹{inv['amount']:,}, issued {inv['issued_on']}, {inv['status']}." if inv else f"No {iid}.")
    return {"messages": [AIMessage(" ".join(parts) or "Tell me a customer id (C001) or invoice id (INV-1001).")]}


def refund(state: State) -> State:
    text = _last_user_text(state)
    m = INVOICE_RE.search(text)
    if not m:
        return {"messages": [AIMessage("Which invoice? Please give the id, e.g. INV-1001.")]}
    check = store.refund_check(m.group(0))
    if not check["allowed"]:
        return {"messages": [AIMessage(f"Can't refund {m.group(0).upper()}: {check['reason']}.")]}

    inv = check["invoice"]
    if check["needs_approval"]:
        decision = interrupt(
            {
                "type": "refund_approval",
                "invoice_id": inv["id"],
                "amount": inv["amount"],
                "customer_id": inv["customer_id"],
                "reason": "amount above approval limit",
            }
        )
        if not decision.get("approved"):
            who = decision.get("approver", "finance")
            return {"messages": [AIMessage(f"Refund for {inv['id']} was declined by {who}.")]}
        store.mark_refunded(inv["id"])
        return {
            "messages": [
                AIMessage(
                    f"Approved by {decision.get('approver', 'finance')}. "
                    f"Refund of ₹{inv['amount']:,} for {inv['id']} is processing."
                )
            ]
        }

    store.mark_refunded(inv["id"])
    return {"messages": [AIMessage(f"Refund of ₹{inv['amount']:,} for {inv['id']} is processing (5-7 working days).")]}


def research(state: State) -> State:
    if get_chat_model() is None:
        return {"messages": [AIMessage("Research needs an LLM. Set LLM_PROVIDER and an API key.")]}
    from app.crew import run_research

    return {"messages": [AIMessage(run_research(_last_user_text(state)))]}


def _pick(state: State) -> str:
    return state["intent"]


def build_graph(checkpointer=None):
    g = StateGraph(State)
    g.add_node("route", route)
    g.add_node("policy", policy)
    g.add_node("ops", ops)
    g.add_node("refund", refund)
    g.add_node("research", research)
    g.add_edge(START, "route")
    g.add_conditional_edges("route", _pick, ["policy", "ops", "refund", "research"])
    for n in ("policy", "ops", "refund", "research"):
        g.add_edge(n, END)
    return g.compile(checkpointer=checkpointer or InMemorySaver())


def pending_interrupt(snapshot) -> dict | None:
    for task in snapshot.tasks or ():
        for intr in task.interrupts or ():
            return intr.value
    return None


def dumps(x) -> str:
    return json.dumps(x, default=str)

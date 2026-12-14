"""HTTP + WebSocket + GraphQL API in front of the LangGraph workflow.

POST /chat                    one-shot turn
POST /threads/{id}/approve    resume a run paused for refund approval
WS   /ws/{thread_id}          streams each graph step as it happens
POST /graphql                 tickets / customers / invoices for the dashboard
"""

import uuid
from contextlib import asynccontextmanager

import strawberry
from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from langchain_core.messages import AIMessage, HumanMessage
from langgraph.types import Command
from pydantic import BaseModel
from strawberry.fastapi import GraphQLRouter

from app import store
from app.graph import build_graph, pending_interrupt
from app.observability import run_config

graph = build_graph()


@asynccontextmanager
async def lifespan(_: FastAPI):
    store.seed()
    yield


app = FastAPI(title="Agentic Ops Assistant", version="0.1.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


# ---------------- REST ----------------


class ChatIn(BaseModel):
    message: str
    thread_id: str | None = None


class ApproveIn(BaseModel):
    approved: bool
    approver: str = "finance-lead"


class ChatOut(BaseModel):
    thread_id: str
    reply: str | None
    intent: str | None = None
    pending_approval: dict | None = None


async def _result(thread_id: str) -> ChatOut:
    snap = await graph.aget_state(run_config(thread_id))
    pending = pending_interrupt(snap)
    msgs = snap.values.get("messages", [])
    reply = msgs[-1].content if msgs and isinstance(msgs[-1], AIMessage) and not pending else None
    return ChatOut(thread_id=thread_id, reply=reply, intent=snap.values.get("intent"), pending_approval=pending)


@app.get("/health")
def health():
    return {"ok": True}


@app.post("/chat", response_model=ChatOut)
async def chat(body: ChatIn):
    tid = body.thread_id or uuid.uuid4().hex
    await graph.ainvoke({"messages": [HumanMessage(body.message)]}, run_config(tid))
    return await _result(tid)


@app.post("/threads/{thread_id}/approve", response_model=ChatOut)
async def approve(thread_id: str, body: ApproveIn):
    snap = await graph.aget_state(run_config(thread_id))
    if not pending_interrupt(snap):
        raise HTTPException(409, "nothing waiting for approval on this thread")
    await graph.ainvoke(Command(resume=body.model_dump()), run_config(thread_id))
    return await _result(thread_id)


# ---------------- WebSocket streaming ----------------


@app.websocket("/ws/{thread_id}")
async def ws_chat(ws: WebSocket, thread_id: str):
    await ws.accept()
    cfg = run_config(thread_id)
    try:
        while True:
            msg = await ws.receive_json()
            if msg.get("type") == "approve":
                payload = Command(resume={"approved": bool(msg.get("approved")), "approver": msg.get("approver", "ui")})
            else:
                payload = {"messages": [HumanMessage(msg["text"])]}

            async for update in graph.astream(payload, cfg, stream_mode="updates"):
                for node, data in update.items():
                    if node == "__interrupt__":
                        await ws.send_json({"type": "approval_required", "data": data[0].value})
                        continue
                    await ws.send_json({"type": "step", "node": node})
                    for m in (data or {}).get("messages", []):
                        await ws.send_json({"type": "message", "text": m.content})
            await ws.send_json({"type": "done"})
    except WebSocketDisconnect:
        return


# ---------------- GraphQL ----------------


@strawberry.type
class Invoice:
    id: str
    amount: int
    issued_on: str
    status: str


@strawberry.type
class Customer:
    id: str
    name: str
    email: str
    plan: str

    @strawberry.field
    def invoices(self) -> list[Invoice]:
        return [
            Invoice(**{k: i[k] for k in ("id", "amount", "issued_on", "status")}) for i in store.list_invoices(self.id)
        ]


@strawberry.type
class Ticket:
    id: int
    customer_id: str
    subject: str
    priority: str
    status: str
    created_on: str


@strawberry.type
class Query:
    @strawberry.field
    def tickets(self, status: str | None = None) -> list[Ticket]:
        return [Ticket(**t) for t in store.list_tickets(status)]

    @strawberry.field
    def customer(self, id: str) -> Customer | None:
        c = store.get_customer(id)
        return Customer(**c) if c else None

    @strawberry.field
    def customers(self, search: str = "") -> list[Customer]:
        return [Customer(**c) for c in store.find_customer(search)]


@strawberry.type
class Mutation:
    @strawberry.mutation
    def open_ticket(self, customer_id: str, subject: str, priority: str = "P3") -> Ticket:
        return Ticket(**store.create_ticket(customer_id, subject, priority))


app.include_router(GraphQLRouter(strawberry.Schema(query=Query, mutation=Mutation)), prefix="/graphql")

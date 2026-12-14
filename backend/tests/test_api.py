from fastapi.testclient import TestClient

from app.main import app


def test_chat_and_approval_over_rest():
    with TestClient(app) as c:
        r = c.post("/chat", json={"message": "Please issue a refund for INV-1002"}).json()
        assert r["pending_approval"]["amount"] == 48000 and r["reply"] is None
        done = c.post(f"/threads/{r['thread_id']}/approve", json={"approved": True, "approver": "priya"}).json()
        assert "Approved by priya" in done["reply"]
        assert c.post(f"/threads/{r['thread_id']}/approve", json={"approved": True}).status_code == 409


def test_websocket_streams_steps_and_approval():
    with TestClient(app) as c, c.websocket_connect("/ws/ws-thread") as ws:
        ws.send_json({"type": "message", "text": "Please issue a refund for INV-1002"})
        events = []
        while (e := ws.receive_json())["type"] != "done":
            events.append(e)
        assert {"type": "step", "node": "route"} in events
        assert any(e["type"] == "approval_required" for e in events)

        ws.send_json({"type": "approve", "approved": True, "approver": "ui-user"})
        msgs = []
        while (e := ws.receive_json())["type"] != "done":
            msgs.append(e)
        assert any("Approved by ui-user" in e.get("text", "") for e in msgs)


def test_graphql_queries_and_mutation():
    with TestClient(app) as c:
        q = '{ customer(id: "C002") { name plan invoices { id amount } } }'
        data = c.post("/graphql", json={"query": q}).json()["data"]["customer"]
        assert data["name"] == "PaySetu" and data["invoices"][0]["amount"] == 48000

        m = 'mutation { openTicket(customerId: "C003", subject: "Login loop", priority: "P1") { id priority } }'
        assert c.post("/graphql", json={"query": m}).json()["data"]["openTicket"]["priority"] == "P1"
        assert len(c.post("/graphql", json={"query": "{ tickets { id } }"}).json()["data"]["tickets"]) == 1

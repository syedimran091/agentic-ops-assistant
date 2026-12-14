"""A tiny business database (customers, invoices, tickets) the agents act on.

Plain sqlite3 on purpose: the interesting part of this repo is the agent layer,
and every tool here is easy to read and test.
"""

import sqlite3
from contextlib import contextmanager
from datetime import date, timedelta

from app.config import get_settings

SCHEMA = """
CREATE TABLE IF NOT EXISTS customers (
  id TEXT PRIMARY KEY, name TEXT NOT NULL, email TEXT NOT NULL, plan TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS invoices (
  id TEXT PRIMARY KEY, customer_id TEXT NOT NULL REFERENCES customers(id),
  amount INTEGER NOT NULL, issued_on TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'paid'
);
CREATE TABLE IF NOT EXISTS tickets (
  id INTEGER PRIMARY KEY AUTOINCREMENT, customer_id TEXT NOT NULL REFERENCES customers(id),
  subject TEXT NOT NULL, priority TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'open',
  created_on TEXT NOT NULL
);
"""


@contextmanager
def connect():
    conn = sqlite3.connect(get_settings().db_path)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def seed(today: date | None = None) -> None:
    today = today or date.today()
    with connect() as c:
        c.executescript(SCHEMA)
        if c.execute("SELECT COUNT(*) FROM customers").fetchone()[0]:
            return
        c.executemany(
            "INSERT INTO customers VALUES (?,?,?,?)",
            [
                ("C001", "Kirana AI", "ops@kirana.ai", "Growth"),
                ("C002", "PaySetu", "finance@paysetu.in", "Enterprise"),
                ("C003", "Chai Point Labs", "hello@chaipoint.dev", "Starter"),
            ],
        )
        c.executemany(
            "INSERT INTO invoices VALUES (?,?,?,?,?)",
            [
                ("INV-1001", "C001", 4999, str(today - timedelta(days=10)), "paid"),
                ("INV-1002", "C002", 48000, str(today - timedelta(days=5)), "paid"),
                ("INV-1003", "C003", 999, str(today - timedelta(days=45)), "paid"),
            ],
        )


def get_customer(customer_id: str) -> dict | None:
    with connect() as c:
        row = c.execute("SELECT * FROM customers WHERE id = ?", (customer_id.upper(),)).fetchone()
        return dict(row) if row else None


def find_customer(query: str) -> list[dict]:
    with connect() as c:
        q = f"%{query.lower()}%"
        rows = c.execute(
            "SELECT * FROM customers WHERE lower(name) LIKE ? OR lower(email) LIKE ? OR lower(id) LIKE ?", (q, q, q)
        ).fetchall()
        return [dict(r) for r in rows]


def get_invoice(invoice_id: str) -> dict | None:
    with connect() as c:
        row = c.execute("SELECT * FROM invoices WHERE id = ?", (invoice_id.upper(),)).fetchone()
        return dict(row) if row else None


def list_invoices(customer_id: str) -> list[dict]:
    with connect() as c:
        rows = c.execute("SELECT * FROM invoices WHERE customer_id = ? ORDER BY issued_on DESC", (customer_id.upper(),))
        return [dict(r) for r in rows]


def create_ticket(customer_id: str, subject: str, priority: str = "P3") -> dict:
    if priority not in {"P1", "P2", "P3"}:
        raise ValueError("priority must be P1, P2 or P3")
    if not get_customer(customer_id):
        raise ValueError(f"unknown customer {customer_id}")
    with connect() as c:
        cur = c.execute(
            "INSERT INTO tickets (customer_id, subject, priority, created_on) VALUES (?,?,?,?)",
            (customer_id.upper(), subject.strip(), priority, str(date.today())),
        )
        return dict(c.execute("SELECT * FROM tickets WHERE id = ?", (cur.lastrowid,)).fetchone())


def list_tickets(status: str | None = None) -> list[dict]:
    with connect() as c:
        if status:
            rows = c.execute("SELECT * FROM tickets WHERE status = ? ORDER BY id DESC", (status,))
        else:
            rows = c.execute("SELECT * FROM tickets ORDER BY id DESC")
        return [dict(r) for r in rows]


def refund_check(invoice_id: str, today: date | None = None) -> dict:
    """Policy check only, no money moves. Returns whether a refund is allowed and
    whether it needs a human approver."""
    inv = get_invoice(invoice_id)
    if not inv:
        return {"allowed": False, "reason": f"invoice {invoice_id} not found"}
    if inv["status"] == "refunded":
        return {"allowed": False, "reason": "already refunded", "invoice": inv}
    age = ((today or date.today()) - date.fromisoformat(inv["issued_on"])).days
    if age > 30:
        return {"allowed": False, "reason": f"invoice is {age} days old (limit 30)", "invoice": inv}
    needs_approval = inv["amount"] > get_settings().refund_approval_limit
    return {"allowed": True, "needs_approval": needs_approval, "invoice": inv}


def mark_refunded(invoice_id: str) -> dict:
    with connect() as c:
        c.execute("UPDATE invoices SET status = 'refunded' WHERE id = ?", (invoice_id.upper(),))
    return get_invoice(invoice_id)

"""LangChain tools over the store. The same functions are exposed over MCP in
mcp_server.py, so any MCP client (Claude Desktop, Cursor, the OpenAI Agents SDK)
can use them too."""

import json

from langchain_core.tools import tool

from app import store


def _j(x) -> str:
    return json.dumps(x, default=str)


@tool
def lookup_customer(query: str) -> str:
    """Find customers by id (C001), name or email. Returns a JSON list."""
    return _j(store.find_customer(query))


@tool
def customer_invoices(customer_id: str) -> str:
    """List a customer's invoices, newest first."""
    return _j(store.list_invoices(customer_id))


@tool
def open_ticket(customer_id: str, subject: str, priority: str = "P3") -> str:
    """Open a support ticket. priority is P1 (service down), P2 (broken with workaround) or P3."""
    return _j(store.create_ticket(customer_id, subject, priority))


@tool
def check_refund(invoice_id: str) -> str:
    """Check refund policy for an invoice. Does NOT issue the refund."""
    return _j(store.refund_check(invoice_id))


OPS_TOOLS = [lookup_customer, customer_invoices, open_ticket, check_refund]

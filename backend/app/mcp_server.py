"""MCP server exposing the ops tools.

Run over stdio (what Claude Desktop / Cursor / the Agents SDK expect):
    python -m app.mcp_server
or over HTTP:
    python -m app.mcp_server --http
"""

import sys

from mcp.server import MCPServer
from mcp.types import ToolAnnotations

from app import store

mcp = MCPServer(
    name="ops-tools",
    instructions="Customer, invoice and ticket tools for a small SaaS support team. "
    "check_refund never moves money; issuing refunds is not exposed here on purpose.",
)


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True))
def lookup_customer(query: str) -> list[dict]:
    """Find customers by id (e.g. C001), name or email."""
    return store.find_customer(query)


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True))
def customer_invoices(customer_id: str) -> list[dict]:
    """List a customer's invoices, newest first."""
    return store.list_invoices(customer_id)


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True))
def check_refund(invoice_id: str) -> dict:
    """Check the refund policy for an invoice. Read-only."""
    return store.refund_check(invoice_id)


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=False, idempotentHint=False))
def open_ticket(customer_id: str, subject: str, priority: str = "P3") -> dict:
    """Open a support ticket. priority: P1, P2 or P3."""
    return store.create_ticket(customer_id, subject, priority)


@mcp.resource("ops://tickets/open")
def open_tickets() -> list[dict]:
    """All open tickets."""
    return store.list_tickets("open")


if __name__ == "__main__":
    store.seed()
    mcp.run("streamable-http" if "--http" in sys.argv else "stdio")

"""Same tools, different runtime: an OpenAI Agents SDK triage agent that hands
off to billing or support specialists, all using the tools from our MCP server.

    OPENAI_API_KEY=... python -m app.agents_sdk "What has C002 been billed?"
"""

import asyncio
import sys
from pathlib import Path

from agents import Agent, Runner
from agents.mcp import MCPServerStdio

BACKEND = Path(__file__).resolve().parent.parent


def mcp_server() -> MCPServerStdio:
    return MCPServerStdio(
        params={"command": sys.executable, "args": ["-m", "app.mcp_server"], "cwd": str(BACKEND)},
        cache_tools_list=True,
        name="ops-tools",
    )


def build_agents(server: MCPServerStdio) -> Agent:
    billing = Agent(
        name="Billing",
        handoff_description="Invoices, refunds, plan changes",
        instructions="Answer billing questions with the tools. Never promise a refund; use check_refund and report.",
        mcp_servers=[server],
    )
    support = Agent(
        name="Support",
        handoff_description="Bugs, outages, opening tickets",
        instructions="Open tickets with the right priority: P1 only if the service is down.",
        mcp_servers=[server],
    )
    return Agent(
        name="Triage",
        instructions="Work out what the user needs and hand off to Billing or Support.",
        handoffs=[billing, support],
    )


async def ask(question: str) -> str:
    async with mcp_server() as server:
        result = await Runner.run(build_agents(server), question)
        return str(result.final_output)


if __name__ == "__main__":
    print(asyncio.run(ask(" ".join(sys.argv[1:]) or "List invoices for C001")))

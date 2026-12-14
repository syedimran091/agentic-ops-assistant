"""CrewAI crew for account research before a renewal or escalation call.

Two agents in sequence: an analyst who gathers what we know about the account
(through our own tools, not the open web) and a writer who turns it into a brief.
"""

import json

from crewai import LLM, Agent, Crew, Process, Task
from crewai.tools import tool

from app import store
from app.config import get_settings


@tool("Customer lookup")
def crew_lookup(query: str) -> str:
    """Find customers by id, name or email and include their invoices."""
    out = []
    for c in store.find_customer(query):
        c["invoices"] = store.list_invoices(c["id"])
        out.append(c)
    return json.dumps(out)


@tool("Open tickets")
def crew_tickets(_: str = "") -> str:
    """List all open support tickets."""
    return json.dumps(store.list_tickets("open"))


def build_crew(topic: str) -> Crew:
    s = get_settings()
    provider = s.llm_provider if s.llm_provider in {"openai", "anthropic", "ollama"} else "openai"
    llm = LLM(model=f"{provider}/{s.llm_model}", base_url=s.ollama_base_url if provider == "ollama" else None)

    analyst = Agent(
        role="Account analyst",
        goal="Collect every relevant fact about the account from internal tools",
        backstory="You've run customer success for B2B SaaS and you never state a number you didn't look up.",
        tools=[crew_lookup, crew_tickets],
        llm=llm,
        allow_delegation=False,
    )
    writer = Agent(
        role="Brief writer",
        goal="Write a one-page brief an account manager can read in two minutes",
        backstory="You write short, plain briefs with risks first.",
        llm=llm,
        allow_delegation=False,
    )
    gather = Task(
        description=f"Research this request using the tools: {topic}",
        expected_output="Bullet list of facts with the tool each came from",
        agent=analyst,
    )
    brief = Task(
        description="Turn the facts into a brief: account summary, billing, open issues, risks, suggested next step.",
        expected_output="Markdown brief under 250 words",
        agent=writer,
        context=[gather],
    )
    return Crew(agents=[analyst, writer], tasks=[gather, brief], process=Process.sequential, verbose=False)


def run_research(topic: str) -> str:
    return str(build_crew(topic).kickoff())

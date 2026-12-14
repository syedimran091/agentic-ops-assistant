"""The LLM-only paths (CrewAI, AutoGen, Agents SDK) can't run without a key in CI,
but we can still check they're wired correctly: right agents, tools, handoffs."""

import os

import pytest

os.environ.setdefault("OPENAI_API_KEY", "sk-test-not-used")


def test_crewai_crew_wiring():
    pytest.importorskip("crewai")
    from app.crew import build_crew, crew_lookup

    crew = build_crew("Prepare a renewal brief for PaySetu")
    assert [a.role for a in crew.agents] == ["Account analyst", "Brief writer"]
    assert crew.tasks[1].context == [crew.tasks[0]]
    # the crew tool really hits our store
    assert "PaySetu" in crew_lookup.run("paysetu")


def test_agents_sdk_triage_handoffs():
    pytest.importorskip("agents")
    from app.agents_sdk import build_agents, mcp_server

    triage = build_agents(mcp_server())
    assert [h.name for h in triage.handoffs] == ["Billing", "Support"]
    assert all(h.mcp_servers for h in triage.handoffs)


def test_autogen_team_wiring():
    pytest.importorskip("autogen_agentchat")
    from app.email_review import build_team

    team, _client = build_team()
    assert [p.name for p in team._participants] == ["drafter", "reviewer"]


def test_chroma_backend_retrieval(tmp_path, monkeypatch):
    pytest.importorskip("chromadb")
    from app import rag
    from app.config import get_settings

    monkeypatch.setenv("VECTOR_STORE", "chroma")
    monkeypatch.setenv("CHROMA_PATH", str(tmp_path))
    get_settings.cache_clear()
    rag.get_index.cache_clear()
    try:
        assert rag.retrieve("Growth plan price per month")[0].file == "plans.md"
    finally:
        monkeypatch.undo()
        get_settings.cache_clear()
        rag.get_index.cache_clear()

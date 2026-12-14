"""Tracing. Langfuse if its keys are set; LangSmith picks itself up from
LANGSMITH_TRACING=true + LANGSMITH_API_KEY with no code needed."""

from app.config import get_settings


def callbacks() -> list:
    s = get_settings()
    if s.langfuse_public_key and s.langfuse_secret_key:
        from langfuse.langchain import CallbackHandler

        return [CallbackHandler()]
    return []


def run_config(thread_id: str) -> dict:
    return {"configurable": {"thread_id": thread_id}, "callbacks": callbacks(), "metadata": {"thread_id": thread_id}}

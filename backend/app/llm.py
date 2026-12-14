from langchain_core.language_models.chat_models import BaseChatModel

from app.config import get_settings


def get_chat_model(temperature: float = 0.0) -> BaseChatModel | None:
    """None means no LLM is configured; graph nodes then use deterministic fallbacks
    so the whole app (and CI) runs without API keys."""
    s = get_settings()
    match s.llm_provider:
        case "openai":
            from langchain_openai import ChatOpenAI

            return ChatOpenAI(model=s.llm_model, temperature=temperature)
        case "anthropic":
            from langchain_anthropic import ChatAnthropic

            return ChatAnthropic(model=s.llm_model, temperature=temperature)
        case "ollama":
            from langchain_ollama import ChatOllama

            return ChatOllama(model=s.llm_model, base_url=s.ollama_base_url, temperature=temperature)
        case "fake":
            return None
        case other:
            raise ValueError(f"unknown LLM_PROVIDER={other!r}")

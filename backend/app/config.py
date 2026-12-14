from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # openai | anthropic | ollama | fake
    llm_provider: str = "fake"
    llm_model: str = "gpt-4o-mini"
    ollama_base_url: str = "http://localhost:11434"

    # qdrant | chroma | pinecone
    vector_store: str = "qdrant"
    qdrant_url: str | None = None  # None -> in-memory Qdrant
    chroma_path: str = str(ROOT / ".chroma")
    pinecone_index: str = "ops-docs"
    # openai | hf | hash
    embed_provider: str = "hash"
    embed_dim: int = 384

    db_path: str = str(ROOT / "data" / "ops.db")
    docs_dir: str = str(ROOT / "data" / "docs")

    refund_approval_limit: int = 5000  # rupees; above this a human must approve

    langfuse_public_key: str | None = None
    langfuse_secret_key: str | None = None


@lru_cache
def get_settings() -> Settings:
    return Settings()

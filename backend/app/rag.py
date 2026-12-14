"""Policy Q&A over data/docs with LlamaIndex.

Vector store is pluggable (Qdrant by default, in-memory unless QDRANT_URL is set;
Chroma and Pinecone via VECTOR_STORE). Every answer comes back with the file and
chunk it was grounded on, and the agent is told to refuse when retrieval is weak.
"""

import hashlib
import math
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from llama_index.core import Document, Settings, StorageContext, VectorStoreIndex
from llama_index.core.embeddings import BaseEmbedding
from llama_index.core.node_parser import MarkdownNodeParser, SentenceSplitter

from app.config import get_settings
from app.llm import get_chat_model

MIN_SCORE = 0.15  # below this we say "not in the docs" instead of guessing


STOPWORDS = frozenset(
    "a an and are as at be by can do does for from how i in is it of on or our the to we what when who why will "
    "with you your up any this that there their".split()
)


class HashEmbedding(BaseEmbedding):
    """Deterministic bag-of-words embedding (hashing trick, stopwords dropped,
    crude plural stemming). Lets tests and CI run retrieval end-to-end with no
    model download and no API key. Swap for EMBED_PROVIDER=openai|hf in real use."""

    dim: int = 2048

    def _vec(self, text: str) -> list[float]:
        v = [0.0] * self.dim
        for tok in re.findall(r"[a-z0-9₹]+", text.lower()):
            if tok in STOPWORDS:
                continue
            tok = tok[:-1] if len(tok) > 3 and tok.endswith("s") else tok
            h = int(hashlib.md5(tok.encode()).hexdigest(), 16)
            v[h % self.dim] += 1.0
        n = math.sqrt(sum(x * x for x in v)) or 1.0
        return [x / n for x in v]

    def _get_text_embedding(self, text: str) -> list[float]:
        return self._vec(text)

    def _get_query_embedding(self, query: str) -> list[float]:
        return self._vec(query)

    async def _aget_query_embedding(self, query: str) -> list[float]:
        return self._vec(query)


def _embed_model():
    s = get_settings()
    if s.embed_provider == "openai":
        from llama_index.embeddings.openai import OpenAIEmbedding

        return OpenAIEmbedding(model="text-embedding-3-small")
    if s.embed_provider == "hf":
        from llama_index.embeddings.huggingface import HuggingFaceEmbedding

        return HuggingFaceEmbedding(model_name="BAAI/bge-small-en-v1.5")
    return HashEmbedding()


def _vector_store():
    s = get_settings()
    if s.vector_store == "qdrant":
        import qdrant_client
        from llama_index.vector_stores.qdrant import QdrantVectorStore

        client = (
            qdrant_client.QdrantClient(url=s.qdrant_url) if s.qdrant_url else qdrant_client.QdrantClient(":memory:")
        )
        return QdrantVectorStore(client=client, collection_name="ops_docs")
    if s.vector_store == "chroma":
        import chromadb
        from llama_index.vector_stores.chroma import ChromaVectorStore

        coll = chromadb.PersistentClient(path=s.chroma_path).get_or_create_collection("ops_docs")
        return ChromaVectorStore(chroma_collection=coll)
    if s.vector_store == "pinecone":
        from llama_index.vector_stores.pinecone import PineconeVectorStore
        from pinecone import Pinecone

        return PineconeVectorStore(pinecone_index=Pinecone().Index(s.pinecone_index))
    raise ValueError(f"unknown VECTOR_STORE={s.vector_store!r}")


def load_documents(docs_dir: str) -> list[Document]:
    return [
        Document(text=p.read_text(), metadata={"file": p.name}, id_=p.name) for p in sorted(Path(docs_dir).glob("*.md"))
    ]


@lru_cache
def get_index() -> VectorStoreIndex:
    Settings.embed_model = _embed_model()
    Settings.llm = None  # we synthesise answers ourselves with LangChain
    docs = load_documents(get_settings().docs_dir)
    # split on markdown headings first, then cap chunk size
    nodes = SentenceSplitter(chunk_size=256, chunk_overlap=32).get_nodes_from_documents(
        MarkdownNodeParser().get_nodes_from_documents(docs)
    )
    storage = StorageContext.from_defaults(vector_store=_vector_store())
    return VectorStoreIndex(nodes, storage_context=storage)


@dataclass
class Hit:
    file: str
    text: str
    score: float


def retrieve(question: str, k: int = 3) -> list[Hit]:
    nodes = get_index().as_retriever(similarity_top_k=k).retrieve(question)
    return [Hit(file=n.node.metadata.get("file", "?"), text=n.node.get_content(), score=n.score or 0.0) for n in nodes]


def answer(question: str) -> dict:
    hits = [h for h in retrieve(question) if h.score >= MIN_SCORE]
    if not hits:
        return {"answer": "I couldn't find that in our policy docs.", "sources": []}

    context = "\n\n".join(f"[{i + 1}] ({h.file})\n{h.text}" for i, h in enumerate(hits))
    llm = get_chat_model()
    if llm is None:
        text = hits[0].text.strip()
    else:
        msg = llm.invoke(
            "Answer the question using only the context. Cite like [1]. "
            "If the context doesn't contain the answer, say so.\n\n"
            f"Context:\n{context}\n\nQuestion: {question}"
        )
        text = msg.content
    return {"answer": text, "sources": [{"file": h.file, "score": round(h.score, 3)} for h in hits]}

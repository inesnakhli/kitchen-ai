"""RAG: embed the question, fetch top-k recipes from pgvector, a small local LLM answers with citations."""

import time
from typing import Protocol

import httpx

from .config import Settings
from .prompts import Prompt, load_prompt
from .store import VectorStore


class Embedder(Protocol):
    def embed_documents(self, texts: list[str]) -> list[list[float]]: ...
    def embed_query(self, text: str) -> list[float]: ...


class Generator(Protocol):
    model: str

    def generate(self, messages: list[dict]) -> str: ...


class OllamaGenerator:
    def __init__(self, base_url: str, model: str, num_ctx: int = 4096, max_tokens: int = 350, timeout: float = 600,
                 transport: httpx.BaseTransport | None = None):
        self.model, self.num_ctx, self.max_tokens = model, num_ctx, max_tokens
        self._client = httpx.Client(base_url=base_url, timeout=timeout, transport=transport)

    def generate(self, messages: list[dict]) -> str:
        resp = self._client.post(
            "/api/chat",
            json={
                "model": self.model,
                "messages": messages,
                "stream": False,
                "keep_alive": "10m",
                "options": {"temperature": 0.2, "num_ctx": self.num_ctx, "num_predict": self.max_tokens},
            },
        )
        resp.raise_for_status()
        return resp.json()["message"]["content"].strip()


def format_context(hits: list[dict]) -> str:
    blocks = []
    for h in hits:
        steps = " ".join(h["directions"])[:600]
        blocks.append(f"[{h['n']}] {h['title']}\nIngredients: {', '.join(h['ingredients'])}\nSteps: {steps}")
    return "\n\n".join(blocks)


class RecipeRAG:
    def __init__(self, store: VectorStore, embedder: Embedder, generator: Generator, prompt: Prompt | None = None,
                 top_k: int = 3):
        self.store, self.embedder, self.generator = store, embedder, generator
        self.prompt = prompt or load_prompt("answer")
        self.top_k = top_k

    def search(self, query: str, k: int | None = None) -> list[dict]:
        hits = self.store.search(self.embedder.embed_query(query), k or self.top_k)
        return [{"n": n, **r.to_dict(), "score": round(s, 4)} for n, (r, s) in enumerate(hits, start=1)]

    def ask(self, question: str, k: int | None = None) -> dict:
        t0 = time.perf_counter()
        hits = self.search(question, k)
        t1 = time.perf_counter()
        if not hits:
            answer = "My recipe collection is empty: run the ingest step first."
        else:
            answer = self.generator.generate(self.prompt.messages(context=format_context(hits), question=question))
        t2 = time.perf_counter()
        return {
            "answer": answer,
            "sources": [{"n": h["n"], "id": h["id"], "title": h["title"], "score": h["score"]} for h in hits],
            "model": self.generator.model,
            "prompt_version": self.prompt.version,
            "timings": {"retrieval_s": round(t1 - t0, 3), "generation_s": round(t2 - t1, 3)},
        }


def build_rag(settings: Settings | None = None) -> RecipeRAG:
    from .embeddings import OllamaEmbedder
    from .store import PgVectorStore

    s = settings or Settings()
    store = PgVectorStore(s.database_url, s.embed_dim)
    store.init()
    return RecipeRAG(
        store=store,
        embedder=OllamaEmbedder(s.ollama_base_url, s.embed_model, s.embed_doc_prefix, s.embed_query_prefix),
        generator=OllamaGenerator(s.ollama_base_url, s.gen_model, s.num_ctx, s.max_answer_tokens),
        top_k=s.top_k,
    )

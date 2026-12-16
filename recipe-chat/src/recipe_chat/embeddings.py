"""Embeddings through Ollama's /api/embed (nomic-embed-text: 274 MB, fast enough on CPU)."""

import httpx


class OllamaEmbedder:
    def __init__(self, base_url: str, model: str, doc_prefix: str = "", query_prefix: str = "", timeout: float = 120,
                 transport: httpx.BaseTransport | None = None):
        self.model, self.doc_prefix, self.query_prefix = model, doc_prefix, query_prefix
        self._client = httpx.Client(base_url=base_url, timeout=timeout, transport=transport)

    def _embed(self, texts: list[str]) -> list[list[float]]:
        resp = self._client.post("/api/embed", json={"model": self.model, "input": texts})
        resp.raise_for_status()
        return resp.json()["embeddings"]

    def embed_documents(self, texts: list[str], batch_size: int = 32) -> list[list[float]]:
        out: list[list[float]] = []
        for i in range(0, len(texts), batch_size):
            out += self._embed([self.doc_prefix + t for t in texts[i : i + batch_size]])
        return out

    def embed_query(self, text: str) -> list[float]:
        return self._embed([self.query_prefix + text])[0]

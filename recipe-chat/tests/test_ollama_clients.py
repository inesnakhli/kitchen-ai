import json

import httpx

from recipe_chat.embeddings import OllamaEmbedder
from recipe_chat.rag import OllamaGenerator


def test_embedder_batches_and_prefixes():
    seen: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        seen.append(body)
        assert request.url.path == "/api/embed"
        return httpx.Response(200, json={"embeddings": [[float(len(t))] for t in body["input"]]})

    emb = OllamaEmbedder("http://ollama", "nomic-embed-text", "search_document: ", "search_query: ",
                         transport=httpx.MockTransport(handler))
    docs = emb.embed_documents(["a", "bb", "ccc"], batch_size=2)
    assert len(docs) == 3 and len(seen) == 2
    assert seen[0] == {"model": "nomic-embed-text", "input": ["search_document: a", "search_document: bb"]}
    emb.embed_query("x")
    assert seen[-1]["input"] == ["search_query: x"]


def test_generator_payload():
    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        assert request.url.path == "/api/chat"
        assert body["stream"] is False and body["model"] == "qwen2.5:1.5b"
        assert body["options"] == {"temperature": 0.2, "num_ctx": 2048, "num_predict": 100}
        return httpx.Response(200, json={"message": {"role": "assistant", "content": "  Frittata [1]. "}})

    gen = OllamaGenerator("http://ollama", "qwen2.5:1.5b", num_ctx=2048, max_tokens=100,
                          transport=httpx.MockTransport(handler))
    assert gen.generate([{"role": "user", "content": "hi"}]) == "Frittata [1]."

import httpx
import yaml
from fastapi.testclient import TestClient
from mcp import Client

from recipe_chat.api import create_app
from recipe_chat.mcp_server import build_server

from conftest import ROOT


def test_search_ranks_expected_recipe_first(rag):
    hits = rag.search("courgettes and feta", k=3)
    assert hits[0]["title"] == "Courgette and feta frittata"
    assert hits[0]["n"] == 1 and hits[0]["score"] >= hits[1]["score"]


def test_ask_returns_sources_and_prompt_version(rag):
    res = rag.ask("soup with leeks and potatoes")
    assert res["answer"] == "Try Leek and potato soup [1]."
    assert res["sources"][0]["title"] == "Leek and potato soup"
    assert res["prompt_version"] == "1.0.0"
    prompt = rag.generator.messages[0]
    assert "Answer only from the numbered recipes" in prompt[0]["content"]
    assert "Question: soup with leeks and potatoes" in prompt[1]["content"]


def test_eval_set_retrieval_with_bag_of_words(rag):
    """Sanity check of the eval set itself: even a crude embedder finds most expected recipes."""
    import importlib.util

    spec = importlib.util.spec_from_file_location("run_eval", ROOT / "eval" / "run_eval.py")
    run_eval = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(run_eval)
    questions = yaml.safe_load((ROOT / "eval" / "questions.yaml").read_text())
    rows = run_eval.evaluate(rag, questions, k=3, retrieval_only=False)
    summary = run_eval.summarize(rows, retrieval_only=False)
    assert summary["hit_at_k"] >= 0.9
    assert summary["cited"] >= 0.5


def test_api_endpoints(rag):
    client = TestClient(create_app(rag))
    assert client.get("/health").json() == {"status": "ok", "recipes": 12}

    results = client.get("/search", params={"q": "tofu pak choi", "k": 2}).json()["results"]
    assert len(results) == 2 and results[0]["title"].startswith("Tofu noodle")

    body = client.post("/ask", json={"question": "lentil salad with halloumi"}).json()
    assert body["sources"][0]["title"] == "Warm halloumi and lentil salad"

    rid = results[0]["id"]
    assert client.get(f"/recipes/{rid}").json()["title"].startswith("Tofu noodle")
    assert client.get("/recipes/nope").status_code == 404
    assert client.post("/ask", json={"question": "x"}).status_code == 422


async def test_mcp_server_over_api(rag):
    """MCP tool -> HTTP API -> RAG, all in-process."""
    app = create_app(rag)
    server = build_server(lambda: httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://api"))
    async with Client(server) as client:
        tools = {t.name for t in (await client.list_tools()).tools}
        assert tools == {"search_recipes", "get_recipe", "ask_recipes"}
        res = await client.call_tool("search_recipes", {"query": "mushrooms sausages", "k": 2})
        assert not res.is_error
        import json

        results = json.loads(res.content[0].text)["results"]
        assert results[0]["title"] == "Mushroom and sausage risotto"
        assert set(results[0]) == {"id", "title", "ingredients", "score"}

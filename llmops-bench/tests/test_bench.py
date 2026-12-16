import json
from pathlib import Path

import httpx
import yaml

from llmops_bench.bench import Case, Target, keyword_score, stream_chat, summarize
from llmops_bench.metrics import BenchMetrics
from llmops_bench.report import render
from llmops_bench.run import load_config, run_matrix

ROOT = Path(__file__).parent.parent


def sse(chunks: list[str], usage: int | None) -> bytes:
    lines = [f"data: {json.dumps({'choices': [{'delta': {'content': c}}]})}\n\n" for c in chunks]
    if usage is not None:
        lines.append(f"data: {json.dumps({'choices': [], 'usage': {'completion_tokens': usage}})}\n\n")
    lines.append("data: [DONE]\n\n")
    return "".join(lines).encode()


class FakeServers:
    """One MockTransport playing Ollama, llama-server and Prometheus."""

    def __init__(self) -> None:
        self.pulled: list[str] = []
        self.installed = {"qwen2.5:1.5b-instruct-q4_K_M"}
        self.chat_payloads: list[dict] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": m} for m in self.installed]})
        if path == "/api/pull":
            model = json.loads(request.content)["model"]
            self.pulled.append(model)
            self.installed.add(model)
            return httpx.Response(200, json={"status": "success"})
        if path == "/api/ps":
            return httpx.Response(200, json={"models": [{"name": m, "size": 1200 * 2**20} for m in self.installed]})
        if path == "/api/v1/query":
            return httpx.Response(200, json={"data": {"result": [{"value": [0, str(1500 * 2**20)]}]}})
        if path == "/v1/chat/completions":
            body = json.loads(request.content)
            self.chat_payloads.append(body)
            if body["model"] == "broken":
                return httpx.Response(500, text="boom")
            prompt = body["messages"][-1]["content"]
            answer = ["Avocado", " is", " the", " base."] if "guacamole" in prompt else ["I", " do", "n't", " know"]
            return httpx.Response(200, content=sse(answer, usage=len(answer)),
                                  headers={"content-type": "text/event-stream"})
        return httpx.Response(404)


def test_keyword_score():
    assert keyword_score("It is CO2.", ["carbon dioxide|co2"]) == 1.0
    assert keyword_score("Serves 3 people", ["re:\\b3\\b"]) == 1.0
    assert keyword_score("Serves 13 people", ["re:\\b3\\b"]) == 0.0
    assert keyword_score("onion and garlic", ["onion", "garlic", "tomato"]) == 0.667
    assert keyword_score("", ["x"]) == 0.0


async def test_stream_chat_measures_and_scores():
    fake = FakeServers()
    async with httpx.AsyncClient(transport=httpx.MockTransport(fake)) as client:
        t = Target("t", "ollama", "http://ollama:11434", "m")
        r = await stream_chat(client, t, Case("g", "What is in guacamole?", ["avocado"]), max_tokens=50)
    assert r.ok and r.answer == "Avocado is the base." and r.quality == 1.0
    assert r.completion_tokens == 4 and r.ttft_s is not None and r.total_s >= r.ttft_s
    assert fake.chat_payloads[0]["stream"] is True and fake.chat_payloads[0]["max_tokens"] == 50


async def test_stream_chat_error_is_captured():
    async with httpx.AsyncClient(transport=httpx.MockTransport(FakeServers())) as client:
        r = await stream_chat(client, Target("t", "ollama", "http://x", "broken"), Case("c", "hi", []))
    assert not r.ok and "HTTPStatusError" in r.error


async def test_run_matrix_end_to_end():
    targets, cases, defaults = load_config(ROOT / "bench" / "targets.yaml", ROOT / "bench" / "prompts.yaml",
                                           {"ollama": "http://localhost:11434/"},
                                           ["qwen2.5-1.5b-q4-ollama", "qwen2.5-1.5b-q8-ollama",
                                            "qwen2.5-1.5b-q4-llamacpp"])
    assert targets[0].base_url == "http://localhost:11434"  # override applied, trailing slash stripped
    assert targets[2].base_url == "http://llama-server:8080"
    fake, metrics = FakeServers(), BenchMetrics()
    async with httpx.AsyncClient(transport=httpx.MockTransport(fake)) as client:
        summaries, requests = await run_matrix(targets, cases, defaults, metrics, client=client, log=lambda *_: None)

    assert fake.pulled == ["qwen2.5:1.5b-instruct-q8_0"]  # q4 already installed, llama.cpp never pulled
    assert len(requests) == 3 * len(cases)
    s = summaries[0]
    assert s["errors"] == 0 and s["n"] == len(cases)
    assert s["quality"] == round(1 / len(cases), 3)  # only the guacamole prompt answered right
    assert s["memory_mb"] == 1200.0  # from Ollama /api/ps (no Prometheus URL given)
    assert summaries[2]["memory_mb"] is None
    assert metrics.registry.get_sample_value(
        "bench_requests_total", {"target": "qwen2.5-1.5b-q4-ollama", "status": "ok"}) == len(cases)
    assert metrics.registry.get_sample_value("bench_progress_ratio") == 1.0


def test_report_rankings_and_quant_effect():
    def mk(name, quant, tps, q, engine="ollama"):
        return {"name": name, "engine": engine, "model": name, "quant": quant, "family": "qwen", "n": 15,
                "errors": 0, "load_s": 3.0, "ttft_p50": 0.8, "total_p50": 12.0, "tokens_per_s": tps,
                "quality": q, "memory_mb": 1000.0, "extra": {}}

    md = render([mk("q4", "Q4_K_M", 12.0, 0.70), mk("q8", "Q8_0", 7.0, 0.75), mk("slow", "F16", 2.0, 0.9)],
                {"cases": 15, "max_tokens": 200, "temperature": 0})
    assert md.index("| slow |") < md.index("| q8 |") < md.index("| q4 |")  # sorted by quality
    assert "**Fastest**: q4" in md and "**Best quality**: slow" in md
    assert "**Trade-off pick** (best quality at >= 50% of top speed): q8" in md
    assert "Q8 is 0.58x the speed of Q4" in md


def test_config_files_are_consistent():
    targets = yaml.safe_load((ROOT / "bench" / "targets.yaml").read_text())["targets"]
    assert len({t["name"] for t in targets}) == len(targets)
    for t in targets:
        Target(**t)
    for c in yaml.safe_load((ROOT / "bench" / "prompts.yaml").read_text()):
        Case(**c)
        assert c["keywords"]


def test_summarize_handles_all_errors():
    from llmops_bench.bench import RequestResult

    s = summarize(Target("t", "ollama", "u", "m"), [RequestResult("t", "c", ok=False, error="x")], None)
    assert s.errors == 1 and s.quality is None and s.tokens_per_s is None

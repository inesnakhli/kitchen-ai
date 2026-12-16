"""Core benchmark: stream a chat completion from any OpenAI-compatible server and time it.

Ollama and llama.cpp's llama-server both expose POST /v1/chat/completions, so one client
measures both engines the same way:
  ttft_s          time to first token (prompt processing + model load if cold)
  tokens_per_s    decode speed, tokens after the first one / time after the first one
  total_s         full request
  quality         share of expected keywords found in the answer
"""

import json
import re
import statistics
import time
from dataclasses import asdict, dataclass, field

import httpx


@dataclass
class Target:
    name: str
    engine: str          # "ollama" | "llama.cpp"
    base_url: str
    model: str
    quant: str = ""
    family: str = ""
    container: str = ""  # k8s container name, for memory from Prometheus/cAdvisor


@dataclass
class Case:
    id: str
    prompt: str
    keywords: list[str]
    system: str | None = None


@dataclass
class RequestResult:
    target: str
    case: str
    ok: bool
    ttft_s: float | None = None
    total_s: float | None = None
    completion_tokens: int = 0
    tokens_per_s: float | None = None
    quality: float = 0.0
    answer: str = ""
    error: str = ""


@dataclass
class TargetSummary:
    name: str
    engine: str
    model: str
    quant: str
    family: str
    n: int
    errors: int
    load_s: float | None
    ttft_p50: float | None
    total_p50: float | None
    tokens_per_s: float | None
    quality: float | None
    memory_mb: float | None = None
    extra: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return asdict(self)


def keyword_score(text: str, keywords: list[str]) -> float:
    """'a|b' = any alternative; 're:<pattern>' = regex. Case-insensitive."""
    if not keywords:
        return 1.0
    low = text.lower()

    def hit(kw: str) -> bool:
        if kw.startswith("re:"):
            return re.search(kw[3:], text, re.IGNORECASE) is not None
        return any(alt.strip().lower() in low for alt in kw.split("|"))

    return round(sum(hit(k) for k in keywords) / len(keywords), 3)


async def stream_chat(client: httpx.AsyncClient, target: Target, case: Case, max_tokens: int = 200,
                      temperature: float = 0.0) -> RequestResult:
    messages = ([{"role": "system", "content": case.system}] if case.system else []) + [
        {"role": "user", "content": case.prompt}
    ]
    payload = {
        "model": target.model,
        "messages": messages,
        "max_tokens": max_tokens,
        "temperature": temperature,
        "stream": True,
        "stream_options": {"include_usage": True},
    }
    parts: list[str] = []
    chunks, usage, ttft = 0, None, None
    t0 = time.perf_counter()
    try:
        async with client.stream("POST", f"{target.base_url}/v1/chat/completions", json=payload) as resp:
            resp.raise_for_status()
            async for line in resp.aiter_lines():
                if not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if data == "[DONE]":
                    break
                obj = json.loads(data)
                usage = obj.get("usage") or usage
                for choice in obj.get("choices") or []:
                    delta = (choice.get("delta") or {}).get("content") or ""
                    if delta:
                        if ttft is None:
                            ttft = time.perf_counter() - t0
                        parts.append(delta)
                        chunks += 1
    except (httpx.HTTPError, json.JSONDecodeError) as exc:
        return RequestResult(target=target.name, case=case.id, ok=False, error=f"{type(exc).__name__}: {exc}")

    total = time.perf_counter() - t0
    tokens = (usage or {}).get("completion_tokens") or chunks
    decode_time = total - (ttft or 0)
    tps = (tokens - 1) / decode_time if tokens > 1 and decode_time > 0 else None
    answer = "".join(parts)
    return RequestResult(
        target=target.name, case=case.id, ok=True, ttft_s=round(ttft, 3) if ttft else None, total_s=round(total, 3),
        completion_tokens=tokens, tokens_per_s=round(tps, 2) if tps else None,
        quality=keyword_score(answer, case.keywords), answer=answer,
    )


async def ensure_ollama_model(client: httpx.AsyncClient, target: Target) -> None:
    """Pull the model if missing (no-op when present). Pull time is not part of the benchmark."""
    resp = await client.get(f"{target.base_url}/api/tags")
    resp.raise_for_status()
    if any(m.get("name") == target.model or m.get("model") == target.model for m in resp.json().get("models", [])):
        return
    resp = await client.post(f"{target.base_url}/api/pull", json={"model": target.model, "stream": False},
                             timeout=httpx.Timeout(3600))
    resp.raise_for_status()


async def ollama_model_mb(client: httpx.AsyncClient, target: Target) -> float | None:
    """RAM Ollama reports for the loaded model (weights + KV cache)."""
    try:
        resp = await client.get(f"{target.base_url}/api/ps")
        resp.raise_for_status()
    except httpx.HTTPError:
        return None
    for m in resp.json().get("models", []):
        if m.get("name") == target.model or m.get("model") == target.model:
            return round(m.get("size", 0) / 2**20, 1)
    return None


async def prometheus_memory_mb(client: httpx.AsyncClient, prom_url: str, namespace: str, container: str,
                               window_s: int) -> float | None:
    """Peak container working set over the run, from cAdvisor metrics scraped by Prometheus."""
    query = (f'max(max_over_time(container_memory_working_set_bytes{{namespace="{namespace}",'
             f'container="{container}"}}[{max(window_s, 15)}s]))')
    try:
        resp = await client.get(f"{prom_url}/api/v1/query", params={"query": query})
        resp.raise_for_status()
        result = resp.json()["data"]["result"]
    except (httpx.HTTPError, KeyError):
        return None
    return round(float(result[0]["value"][1]) / 2**20, 1) if result else None


def _p50(xs: list[float]) -> float | None:
    return round(statistics.median(xs), 3) if xs else None


def summarize(target: Target, results: list[RequestResult], load_s: float | None) -> TargetSummary:
    ok = [r for r in results if r.ok]
    return TargetSummary(
        name=target.name, engine=target.engine, model=target.model, quant=target.quant, family=target.family,
        n=len(results), errors=len(results) - len(ok),
        load_s=round(load_s, 2) if load_s is not None else None,
        ttft_p50=_p50([r.ttft_s for r in ok if r.ttft_s is not None]),
        total_p50=_p50([r.total_s for r in ok if r.total_s is not None]),
        tokens_per_s=_p50([r.tokens_per_s for r in ok if r.tokens_per_s is not None]),
        quality=round(statistics.mean(r.quality for r in ok), 3) if ok else None,
    )

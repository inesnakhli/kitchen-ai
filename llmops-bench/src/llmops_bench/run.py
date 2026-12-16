"""Run the benchmark matrix.

    llm-bench --targets bench/targets.yaml --prompts bench/prompts.yaml
    llm-bench --only qwen2.5-1.5b-q4-ollama --engine-url ollama=http://localhost:11434   # outside the cluster
    llm-bench --metrics-port 9100 --hold 120 --prometheus-url http://prometheus:9090      # inside k8s (bench-job)

Requests run one at a time: on a 2-4 core CPU, parallel requests only share the same cores
and make every number worse.
"""

import argparse
import asyncio
import datetime as dt
import json
import os
import platform
import sys
import time
from dataclasses import asdict
from pathlib import Path

import httpx
import yaml
from prometheus_client import start_http_server

from .bench import (
    Case,
    Target,
    ensure_ollama_model,
    ollama_model_mb,
    prometheus_memory_mb,
    stream_chat,
    summarize,
)
from .metrics import BenchMetrics
from .report import render

REPORT_START, REPORT_END = "===REPORT START===", "===REPORT END==="


def load_config(targets_path: Path, prompts_path: Path, engine_urls: dict[str, str], only: list[str] | None):
    tcfg = yaml.safe_load(targets_path.read_text(encoding="utf-8"))
    defaults = tcfg.get("defaults", {})
    targets = [Target(**t) for t in tcfg["targets"]]
    for t in targets:
        t.base_url = engine_urls.get(t.engine, t.base_url).rstrip("/")
    if only:
        targets = [t for t in targets if t.name in only]
    cases = [Case(**c) for c in yaml.safe_load(prompts_path.read_text(encoding="utf-8"))]
    return targets, cases, defaults


async def run_matrix(targets: list[Target], cases: list[Case], defaults: dict, metrics: BenchMetrics,
                     prometheus_url: str | None = None, namespace: str = "llm-bench",
                     client: httpx.AsyncClient | None = None, log=print) -> tuple[list[dict], list[dict]]:
    max_tokens = defaults.get("max_tokens", 200)
    temperature = defaults.get("temperature", 0.0)
    repeats = defaults.get("repeats", 1)
    own_client = client is None
    client = client or httpx.AsyncClient(timeout=httpx.Timeout(600, connect=10))
    summaries, requests = [], []
    try:
        for i, target in enumerate(targets, start=1):
            log(f"[{i}/{len(targets)}] {target.name} ({target.engine}, {target.model})")
            if target.engine == "ollama":
                await ensure_ollama_model(client, target)
            started = time.perf_counter()
            # Cold start: first request includes loading the model into RAM. Timed, then discarded.
            warm = await stream_chat(client, target, cases[0], max_tokens=16, temperature=temperature)
            load_s = warm.total_s if warm.ok else None
            if not warm.ok:
                log(f"  warm-up failed: {warm.error}")
            results = []
            for _ in range(repeats):
                for case in cases:
                    r = await stream_chat(client, target, case, max_tokens, temperature)
                    metrics.observe_request(target.name, r.ok, r.total_s)
                    results.append(r)
                    requests.append(asdict(r))
                    status = f"{r.tokens_per_s} tok/s, q={r.quality}" if r.ok else f"ERROR {r.error}"
                    log(f"  {case.id:<14} {status}")
            summary = summarize(target, results, load_s)
            if target.engine == "ollama":
                summary.extra["ollama_model_mb"] = await ollama_model_mb(client, target)
            if prometheus_url and target.container:
                await asyncio.sleep(16)  # let Prometheus scrape the last samples (5 s interval)
                window = int(time.perf_counter() - started)
                summary.memory_mb = await prometheus_memory_mb(client, prometheus_url, namespace, target.container,
                                                               window)
            summary.memory_mb = summary.memory_mb or summary.extra.get("ollama_model_mb")
            metrics.observe_summary(summary)
            metrics.progress.set(i / len(targets))
            summaries.append(summary.to_dict())
            log(f"  => {summary.tokens_per_s} tok/s, TTFT {summary.ttft_p50}s, quality {summary.quality}, "
                f"memory {summary.memory_mb} MB")
    finally:
        if own_client:
            await client.aclose()
    return summaries, requests


def main(argv: list[str] | None = None) -> None:
    here = Path(os.environ.get("BENCH_CONFIG_DIR", Path.cwd() / "bench"))
    ap = argparse.ArgumentParser(prog="llm-bench")
    ap.add_argument("--targets", type=Path, default=here / "targets.yaml")
    ap.add_argument("--prompts", type=Path, default=here / "prompts.yaml")
    ap.add_argument("--only", nargs="*", help="target names")
    ap.add_argument("--engine-url", action="append", default=[], metavar="ENGINE=URL",
                    help="override base_url per engine, e.g. ollama=http://localhost:11434")
    ap.add_argument("--out", type=Path, default=Path("results"))
    ap.add_argument("--metrics-port", type=int, default=None)
    ap.add_argument("--hold", type=int, default=0, help="seconds to keep /metrics up after the run")
    ap.add_argument("--prometheus-url", default=os.environ.get("PROMETHEUS_URL"))
    ap.add_argument("--namespace", default=os.environ.get("POD_NAMESPACE", "llm-bench"))
    args = ap.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):  # Windows consoles: never crash on a character they cannot show
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")

    engine_urls = dict(e.split("=", 1) for e in args.engine_url)
    targets, cases, defaults = load_config(args.targets, args.prompts, engine_urls, args.only)
    metrics = BenchMetrics()
    if args.metrics_port:
        start_http_server(args.metrics_port, registry=metrics.registry)

    summaries, requests = asyncio.run(run_matrix(targets, cases, defaults, metrics, args.prometheus_url,
                                                 args.namespace))
    meta = {"date": dt.datetime.now().isoformat(timespec="minutes"), "cases": len(cases),
            "repeats": defaults.get("repeats", 1), "max_tokens": defaults.get("max_tokens", 200),
            "temperature": defaults.get("temperature", 0.0),
            "host": f"{platform.machine()}, {os.cpu_count()} CPU threads"}
    md = render(summaries, meta)

    out = args.out / dt.datetime.now().strftime("%Y%m%d-%H%M")
    out.mkdir(parents=True, exist_ok=True)
    (out / "summary.json").write_text(json.dumps({"meta": meta, "targets": summaries}, indent=2), encoding="utf-8")
    (out / "requests.jsonl").write_text("\n".join(json.dumps(r) for r in requests) + "\n", encoding="utf-8")
    (out / "report.md").write_text(md, encoding="utf-8")
    print(f"\n{REPORT_START}\n{md}{REPORT_END}\nresults in {out}", flush=True)
    if args.hold:
        print(f"holding /metrics for {args.hold}s", flush=True)
        time.sleep(args.hold)


if __name__ == "__main__":
    main()

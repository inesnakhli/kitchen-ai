# llmops-bench

> "Which small model, at which quantization, on which serving engine, gives the best quality/speed
> trade-off on a 2016 laptop? Measured, monitored, reproducible."

## The matrix

| Axis | Values |
|---|---|
| Model | Qwen2.5 1.5B, Llama 3.2 1B, Gemma 3 1B (instruct) |
| Quantization | Q4_K_M vs Q8_0 |
| Engine | Ollama vs llama.cpp `llama-server` (same Qwen2.5 1.5B Q4_K_M GGUF) |

That makes 7 targets x 15 prompts ([`bench/targets.yaml`](bench/targets.yaml),
[`bench/prompts.yaml`](bench/prompts.yaml)). The full run takes about 30-45 min on a 2016 Core i5.

vLLM and TGI are not in the matrix: they are built for GPUs, and vLLM's CPU backend was designed around
AVX-512, which this laptop lacks. [ADR 0003](../docs/adr/0003-vllm-and-tgi-not-benchmarked.md) explains when I would pick them instead.

## What is measured

For each request, streamed through the OpenAI-compatible `/v1/chat/completions` that both engines expose:

- **TTFT**: time to first token (prompt processing)
- **tokens/s**: decode speed, counting tokens after the first one
- **quality**: share of expected keywords found in the answer (`a|b` alternatives, `re:` regex)
- **cold start**: first request, which includes loading the model into RAM
- **memory**: peak container working set from cAdvisor through Prometheus (and Ollama's `/api/ps` as a fallback)

Requests run one at a time at temperature 0: on 2 cores, parallel requests only split the same CPU.

## Architecture

```mermaid
flowchart LR
    J[bench Job<br/>/metrics :9100] -->|/v1/chat/completions| O[Ollama<br/>1 model loaded at a time]
    J --> L[llama-server<br/>--metrics]
    P[Prometheus<br/>6 h retention] -->|scrape annotated pods| J
    P --> L
    P -->|cAdvisor via API proxy| K[kubelet]
    G[Grafana<br/>provisioned dashboard] --> P
```

- **k3d** (k3s in Docker) runs a single-node cluster in about 500 MB.
  [ADR 0004](../docs/adr/0004-k3d-for-local-kubernetes.md) explains the choice over kind and minikube.
- Ollama runs with `OLLAMA_MAX_LOADED_MODELS=1` and `KEEP_ALIVE=1m`: models swap instead of piling up in RAM.
- The bench runner pulls missing Ollama models itself, so `targets.yaml` is the single source of truth.
- Targets and prompts are mounted from a ConfigMap: edit the YAML and re-run, no image rebuild.
- Prometheus keeps only the 2 cAdvisor series the dashboard uses, so it stays small.

## Run it

Requires Docker, [k3d](https://k3d.io) and kubectl. Free RAM first (`docker compose down` in recipe-chat).

```bash
./scripts/cluster-up.sh       # cluster + Ollama + llama-server + Prometheus + Grafana (~10 min first time)
kubectl -n llm-bench port-forward svc/grafana 3000:3000 &    # http://localhost:3000, dashboard "LLM bench"
./scripts/run-bench.sh        # streams logs, writes results/report-<date>.md
./scripts/cluster-down.sh     # delete everything
```

On Windows (PowerShell, no WSL needed): `winget install -e --id k3d.k3d` and `winget install -e --id Kubernetes.kubectl`,
then the same three steps with `.\scripts\cluster-up.ps1`, `.\scripts\run-bench.ps1`, `.\scripts\cluster-down.ps1`.
Step by step: [docs/INSTALL-WINDOWS.md](../docs/INSTALL-WINDOWS.md).

Without Kubernetes, against a local Ollama:

```bash
pip install -e . && llm-bench --only qwen2.5-1.5b-q4-ollama --engine-url ollama=http://localhost:11434
```

The report ranks the targets, names the fastest, the best quality and the trade-off pick (best quality at
50% or more of top speed), and gives the Q8-vs-Q4 speed and quality ratio for each model.

### Results

_To fill in after running: paste `results/report-*.md` and a Grafana screenshot here._

## Tests

`pip install -e ".[dev]" && pytest -q`. The 7 tests use a mock transport that plays Ollama, llama-server and
Prometheus. They cover SSE parsing, timing, scoring, model pulling, the metrics registry, report rankings
and config consistency.

## Limitations

- Keyword scoring ranks small models against each other. It is not an absolute quality measure.
- Memory for Ollama targets is the Ollama container's working set, which includes the server overhead and any model not yet unloaded.
- One run per target. Use `repeats: 3` in `targets.yaml` for tighter medians (3x the time).

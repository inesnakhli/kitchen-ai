# kitchen-ai

Three small, connected AI projects around my kitchen, built to run entirely on a **2016 laptop with no GPU**
(CPU only, 8 GB RAM). Every run finishes in minutes to a few hours.

| Project | What it does | Skills |
|---|---|---|
| [meal-planner](meal-planner/) | Tell it what's in the fridge: it plans the week's dinners and writes the shopping list | LangGraph multi-agent, MCP server and client, human-in-the-loop, Proof of Value eval |
| [recipe-chat](recipe-chat/) | Ask "what can I cook with courgettes and feta?", get an answer citing my own recipes | RAG, pgvector, FastAPI, Ollama, Docker Compose, MCP server |
| [llmops-bench](llmops-bench/) | Which small model and quantization gives the best quality/speed on modest hardware? | Kubernetes (k3d), Ollama vs llama.cpp, Prometheus, Grafana, model comparison |

Shared across the three: versioned prompts (`prompts/*.yaml`), CI with unit tests and an LLM quality gate
([`.github/workflows`](.github/workflows)), and architecture decision records in [`docs/adr`](docs/adr).

## How it fits together

```mermaid
flowchart LR
    U[Me] -->|CLI| MP[meal-planner<br/>LangGraph agents]
    MP -->|MCP stdio| PS[pantry MCP server<br/>SQLite]
    MP -.->|MCP HTTP, optional| RM[recipes MCP server]
    RM --> API[recipe-chat API<br/>FastAPI]
    API --> PG[(PostgreSQL<br/>pgvector)]
    API --> OL[Ollama<br/>nomic-embed + qwen2.5]
    MP --> OL
    subgraph k3d [llmops-bench on k3d]
        B[bench Job] --> O2[Ollama]
        B --> LS[llama-server]
        P[Prometheus] --> B
        P --> LS
        G[Grafana] --> P
    end
```

## Hardware budget

Assumed machine: 6th-gen Core i5/i7 (2 cores / 4 threads, AVX2, no AVX-512), 8 GB RAM, ~15 GB free disk.

Estimates, to be replaced with measured numbers after the first runs:

| Step | RAM | Time |
|---|---|---|
| recipe-chat: index 12 sample recipes / 1,000 RecipeNLG recipes | ~2 GB | seconds / ~5-10 min |
| recipe-chat: one answer (qwen2.5:1.5b) | ~2.5 GB | 15-40 s |
| meal-planner: one 5-day plan (qwen2.5:3b) | ~3.5 GB | 1-3 min |
| meal-planner: Proof of Value eval, 10 scenarios | ~3.5 GB | 15-30 min |
| llmops-bench: full matrix, 7 targets x 15 prompts | ~5-6 GB | 30-45 min |

Run one project at a time. On Linux, use Docker natively; on Windows, cap Docker Desktop's memory in
`.wslconfig` (`memory=6GB`, see the Windows guide). With only 4 GB RAM, use 1-1.5B models everywhere and the optional hosted API for the agent.

## Quick start

The commands below are for Linux and macOS. **Windows is supported natively** (PowerShell, no WSL
setup needed): follow the step-by-step guide [docs/INSTALL-WINDOWS.md](docs/INSTALL-WINDOWS.md), written for
beginners. The benchmark scripts exist in both versions (`.sh` and `.ps1`).

```bash
# 1. Ollama (https://ollama.com/download), then:
ollama pull qwen2.5:3b

# 2. Recipe chatbot (Docker)
cd recipe-chat && docker compose up -d --build
docker compose exec api python -m recipe_chat.ingest --markdown data/sample

# 3. Meal planner, using the recipe server through MCP
cd ../meal-planner && python -m venv .venv && . .venv/bin/activate && pip install -e .
meal-planner pantry load examples/pantry.json
RECIPE_MCP_URL=http://localhost:8001/mcp meal-planner plan

# 4. Benchmark (stop step 2 first: docker compose down)
cd ../llmops-bench && ./scripts/cluster-up.sh && ./scripts/run-bench.sh
```

Each project's README has the details, the design choices and a results section.

## Repository layout

```
meal-planner/    LangGraph agents, pantry MCP server, PoV eval
recipe-chat/     RAG API, MCP server, docker-compose, eval set
llmops-bench/    bench runner, k8s manifests, Grafana dashboard
docs/adr/        architecture decision records
.github/         CI: unit tests (3 projects) + RAG quality gate with a real model
```

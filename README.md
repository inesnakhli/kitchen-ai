# Kitchen AI
 
Three connected AI projects around cooking: a multi-agent meal planner, a RAG recipe chatbot and an LLM
benchmark on Kubernetes. Everything runs locally with open-source models.
 
## Projects
 
| Project | What it does | Stack |
|---|---|---|
| [meal-planner](meal-planner/) | Plans the week's dinners from what is in the fridge and writes the shopping list | LangGraph, MCP, Ollama, SQLite |
| [recipe-chat](recipe-chat/) | Answers cooking questions from a recipe collection and cites its sources | RAG, FastAPI, PostgreSQL/pgvector, Ollama, Docker Compose |
| [llmops-bench](llmops-bench/) | Compares the speed and answer quality of small LLMs | Kubernetes (k3d), Ollama, llama.cpp, Prometheus, Grafana |
 
## Features
 
- Multi-agent workflow with human approval before the plan is final
- Tools exposed to the agents through two MCP servers
- RAG answers with cited recipes
- Benchmark of 3 models, 2 quantization levels and 2 inference engines
- Unit tests and a RAG quality check in GitHub Actions
 
## Architecture
 
```mermaid
flowchart LR
    U[User] --> MP[meal-planner<br/>LangGraph agents]
    MP -->|MCP| PS[Pantry server<br/>SQLite]
    MP -->|MCP| RM[Recipe server]
    RM --> API[recipe-chat API<br/>FastAPI]
    U --> API
    API --> PG[(PostgreSQL<br/>pgvector)]
    API --> OL[Ollama]
    MP --> OL
```
 
`llmops-bench` runs separately, in its own Kubernetes cluster.
 
## Getting started
 
Requirements: Docker and Python 3.11+ (plus k3d and kubectl for the benchmark).
 
On Windows, follow the [installation guide](docs/INSTALL-WINDOWS.md). On Linux and macOS, from the root of the repository:
 
**1. Recipe chatbot**
 
```bash
cd recipe-chat
docker compose up -d --build
docker compose exec api python -m recipe_chat.ingest --markdown data/sample
```
 
The API documentation is at http://localhost:8000/docs.
 
**2. Meal planner** (with the chatbot running)
 
```bash
docker compose exec ollama ollama pull qwen2.5:3b
cd ../meal-planner
python -m venv .venv && . .venv/bin/activate
pip install -e .
meal-planner pantry load examples/pantry.json
RECIPE_MCP_URL=http://localhost:8001/mcp meal-planner plan
```
 
**3. Benchmark** (stop the chatbot first)
 
```bash
cd ../recipe-chat && docker compose down
cd ../llmops-bench
./scripts/cluster-up.sh
./scripts/run-bench.sh
```
 
## Documentation
 
Each project has its own README. The main technical choices are explained in [docs/adr](docs/adr).
 
# recipe-chat

> "Ask what you can cook with what you have, and get an answer from my own recipes, with the source cited.
> Nothing leaves the laptop."

## How it works

```mermaid
flowchart LR
    Q[question] --> E[embed query<br/>nomic-embed-text]
    E --> V[(pgvector<br/>HNSW, cosine)]
    V -->|top 3 recipes| G[qwen2.5:1.5b<br/>answer with citations]
    G --> A[answer + sources]
    M[MCP server] -->|HTTP| API[FastAPI]
    API --> E
```

- **Ingest** ([`ingest.py`](src/recipe_chat/ingest.py)): Markdown recipes (my own notes, see
  [`data/sample`](data/sample/recipes.md)) or a seeded random sample of
  [RecipeNLG](https://recipenlg.cs.put.poznan.pl/). The full dataset has 2.2M recipes, and embedding all of
  them on a 2016 CPU would take days; 1,000 recipes index in ~5-10 min. Sampling is a single streaming pass
  (reservoir sampling), so the 2 GB CSV is never loaded into RAM.
- **Embeddings**: `nomic-embed-text` through Ollama (274 MB), using its `search_document:` and `search_query:` prefixes.
- **Store**: PostgreSQL + pgvector, one table with an HNSW index. It upserts by content hash, so re-running ingest never duplicates rows.
- **Generation**: `qwen2.5:1.5b`, temperature 0.2, 350 tokens max, with a versioned prompt
  ([`prompts/answer.yaml`](src/recipe_chat/prompts/answer.yaml)) that requires a citation.
- **API**: `GET /health`, `GET /search?q=&k=`, `POST /ask`, `GET /recipes/{id}`.
- **MCP server**: `search_recipes`, `get_recipe`, `ask_recipes` tools on top of the API, over stdio or
  streamable HTTP. The meal-planner agent uses it.

## Run it

```bash
docker compose up -d --build        # first start pulls ~1.3 GB of models
docker compose exec api python -m recipe_chat.ingest --markdown data/sample

curl -s localhost:8000/ask -H 'content-type: application/json' \
  -d '{"question": "what can I cook with courgettes and feta?"}' | python -m json.tool
```

Bigger collection: download RecipeNLG's `full_dataset.csv` into `data/`, then run
`docker compose exec api python -m recipe_chat.ingest --recipenlg data/full_dataset.csv --limit 1000`.

Interactive API docs: http://localhost:8000/docs. The MCP endpoint is `http://localhost:8001/mcp`.

The compose file caps memory at about 4.5 GB in total (Postgres 512 MB, Ollama 4 GB, API 512 MB, MCP 256 MB).
Ollama keeps the embedder and the generator loaded side by side, and handles one request at a time.

## Quality gate

[`eval/questions.yaml`](eval/questions.yaml) holds 12 questions. Each one has an expected recipe and the
keywords a good answer should contain. [`eval/run_eval.py`](eval/run_eval.py) reports:

- **hit@3**: the expected recipe is among the 3 retrieved (retrieval quality)
- **cited**: the answer cites that recipe's number (grounding)
- **keywords**: share of expected keywords in the answer (a crude but stable proxy for answer quality)

The script exits with code 1 below the thresholds. In CI
([`rag-quality-gate.yml`](../.github/workflows/rag-quality-gate.yml)), every change to this project or its
prompts runs the full pipeline with real models (`nomic-embed-text` + `qwen2.5:0.5b`) on the GitHub runner.
A prompt regression fails the build, the same way a unit test would.

```bash
python eval/run_eval.py --retrieval-only     # seconds (or inside Docker: docker compose exec api python eval/run_eval.py)
python eval/run_eval.py                       # ~5-8 min on a 2016 CPU with qwen2.5:1.5b
```

### Results

_To fill in after running: hit@3, cited, keywords and seconds per question, laptop (1.5b) vs CI (0.5b)._

## Tests

`pip install -e ".[dev]" && pytest -q`. The 11 tests cover parsing, reservoir sampling, retrieval ranking,
the API, the MCP chain (MCP to API to RAG, in-process) and the Ollama HTTP contract. The real-pgvector
test runs when `TEST_DATABASE_URL` is set, which CI does.

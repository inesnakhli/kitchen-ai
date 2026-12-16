# meal-planner

> "I tell it what's in the fridge, it plans the week's dinners and writes the shopping list."

A LangGraph multi-agent workflow that talks to its tools exclusively through **MCP**. It runs on a CPU-only
laptop with a 3B model.

## How it works

```mermaid
flowchart TD
    S([start]) --> L[load_context<br/>pantry + candidate recipes via MCP]
    L --> SUP{supervisor}
    SUP -->|no plan / feedback| P[planner agent<br/>LLM, structured output]
    SUP -->|plan not approved| R[review<br/>human-in-the-loop interrupt]
    SUP -->|approved| SH[shopper agent<br/>diff in code, LLM writes list, saves via MCP]
    SUP -->|done| E([end])
    P --> SUP
    R --> SUP
    SH --> SUP
```

- **Pantry MCP server** ([`pantry_server.py`](src/meal_planner/pantry_server.py)) exposes 6 tools over
  SQLite: `list_pantry`, `add_pantry_item`, `remove_pantry_item`, `get_shopping_list`, `add_to_shopping_list`,
  `clear_shopping_list`. Any MCP client can use it, including Claude Desktop.
- **Recipe MCP server** (optional, from [recipe-chat](../recipe-chat)): when connected, the planner gets
  candidate recipes from my own collection that match the soonest-expiring ingredients.
- **Planner agent**: writes N dinners using what expires first. The output is a Pydantic schema,
  decoded under constraints by Ollama, so a 3B model always returns valid JSON.
- **Review**: the graph pauses (`interrupt`) and shows the plan. Press Enter to approve, or type feedback
  ("no fish on Monday") and the planner revises. Capped at 3 revisions.
- **Shopper agent**: *what is missing* is a set difference, computed in code
  ([`ingredients.py`](src/meal_planner/ingredients.py)). The LLM only adds quantities and supermarket aisles.
  Any item it invents is dropped, and any item it forgets is added back.
- **Supervisor**: rule-based routing on the graph state. See [ADR 0002](../docs/adr/0002-structured-output-and-rule-based-supervisor.md).

## Run it

```bash
python -m venv .venv && . .venv/bin/activate      # Windows: py -3.12 -m venv .venv; .\.venv\Scripts\Activate.ps1
pip install -e .                     # add ".[openai]" for the optional hosted API
ollama pull qwen2.5:3b
cp .env.example .env            # settings; read automatically from the current folder

meal-planner pantry load examples/pantry.json     # or: meal-planner pantry add "feta" 200 g --expires 2026-12-15
meal-planner plan                                  # 1-3 min per plan on a 2016 CPU
meal-planner shopping list
```

With recipe-chat running (`docker compose up` in `../recipe-chat`): `RECIPE_MCP_URL=http://localhost:8001/mcp meal-planner plan`.

Use the pantry server from Claude Desktop (`claude_desktop_config.json`):

```json
{"mcpServers": {"pantry": {"command": "/path/to/.venv/bin/pantry-mcp", "env": {"PANTRY_DB": "/path/to/pantry.db"}}}}
```

On Windows, use `C:\\Users\\<you>\\kitchen-ai\\meal-planner\\.venv\\Scripts\\pantry-mcp.exe` and a Windows path
for `PANTRY_DB` (backslashes doubled in JSON).

## Proof of Value

[`eval/run_eval.py`](eval/run_eval.py) runs the agent on 10 realistic fridge states
([`eval/scenarios.yaml`](eval/scenarios.yaml)) with auto-approval and measures:

| Metric | Meaning |
|---|---|
| seconds | time for a full plan and shopping list |
| meals ok | exactly N dinners returned |
| perishable used | share of items with an expiry date that the plan uses |
| urgent used | share of items expiring within 3 days that the plan uses (the anti-waste metric) |
| to buy | shopping list length |

To compare with doing it by hand, plan each scenario yourself once, then fill in
[`eval/manual_baseline.csv`](eval/manual_baseline.csv) with your minutes and how many urgent items you used.

```bash
python eval/run_eval.py              # ~15-30 min for 10 scenarios
python eval/run_eval.py --only s01   # one scenario while iterating on prompts
```

### Results

_To fill in after running on your machine: paste `eval/results/eval-*.md` here._

| model | mean s/plan | valid plans | urgent used | vs manual |
|---|---|---|---|---|
| qwen2.5:3b (Q4_K_M), CPU | | /10 | | |

## Tests

```bash
pip install -e ".[dev]" && pytest -q
```

The 18 tests use a scripted fake LLM and the real MCP server, in-process and as a stdio subprocess. They
cover the full human-in-the-loop flow (reject with feedback, then approve), the revision cap, recipe
candidates from a second MCP server, and hallucination filtering on the shopping list, plus Windows specifics (Notepad-edited `.env`, CSV saved by French Excel).

## Limitations

- Ingredient matching is word-based ("cheddar" matches "cheddar cheese"), with no synonyms ("aubergine" does not match "eggplant").
- Quantities in the pantry are not decremented after planning.
- Plan quality is measured with proxies (waste, validity), not taste.

"""Proof of Value: run the agent on 10 fridge scenarios and measure it.

    python eval/run_eval.py                      # all scenarios, local Ollama
    python eval/run_eval.py --only s01 s04       # subset while iterating

Metrics per scenario:
  seconds         wall-clock time for a full plan + shopping list
  meals_ok        exactly N meals returned
  perishable_used share of pantry items that have an expiry date used in the plan
  urgent_used     share of items expiring within 3 days used in the plan (the anti-waste metric)
  shopping_items  items added to the shopping list

Fill eval/manual_baseline.csv (your own time planning each scenario by hand, and how many
urgent items you used) to get the human vs agent comparison in the report.
"""

import argparse
import asyncio
import csv
import datetime as dt
import json
import statistics
import sys
import tempfile
import time
from pathlib import Path

import yaml

from meal_planner import ingredients
from meal_planner.config import Settings, load_dotenv, make_llm, safe_console
from meal_planner.db import PantryDB
from meal_planner.graph import all_ingredients, build_graph, initial_state
from meal_planner.mcp_tools import Toolbox, pantry_stdio_params

HERE = Path(__file__).parent
URGENT_DAYS = 3


def materialize(pantry: list[dict], today: dt.date) -> list[dict]:
    out = []
    for item in pantry:
        it = {k: v for k, v in item.items() if k != "expires_in_days"}
        if "expires_in_days" in item:
            it["expires_on"] = (today + dt.timedelta(days=item["expires_in_days"])).isoformat()
        out.append(it)
    return out


def score(scenario: dict, result: dict, days: int) -> dict:
    needed = all_ingredients(result["plan"])
    perishable = [i["name"] for i in scenario["pantry"] if "expires_in_days" in i]
    urgent = [i["name"] for i in scenario["pantry"] if i.get("expires_in_days", 99) <= URGENT_DAYS]
    used = ingredients.pantry_used(needed, [i["name"] for i in scenario["pantry"]])

    def ratio(xs: list[str]) -> float | None:
        return round(len(used & set(xs)) / len(xs), 3) if xs else None

    return {
        "meals_ok": len(result["plan"]["meals"]) == days,
        "perishable_used": ratio(perishable),
        "urgent_used": ratio(urgent),
        "urgent_used_count": len(used & set(urgent)),
        "urgent_total": len(urgent),
        "shopping_items": len(result.get("shopping") or []),
        "plan": result["plan"],
    }


async def run_one(scenario: dict, settings: Settings, llm, days: int, today: dt.date) -> dict:
    # ignore_cleanup_errors: on Windows the MCP subprocess may release pantry.db a moment late
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        db_path = str(Path(tmp) / "pantry.db")
        PantryDB(db_path).replace_pantry(materialize(scenario["pantry"], today))
        async with Toolbox() as tb:
            await tb.connect("pantry", pantry_stdio_params(db_path))
            if settings.recipe_mcp_url:
                await tb.connect("recipes", settings.recipe_mcp_url)
            graph = build_graph(llm, tb, settings)
            start = time.perf_counter()
            result = await graph.ainvoke(initial_state(days, auto_approve=True, today=today.isoformat()))
            seconds = round(time.perf_counter() - start, 1)
    return {"scenario": scenario["id"], "seconds": seconds, **score(scenario, result, days),
            "prompt_versions": result["prompt_versions"]}


def load_baseline(path: Path) -> dict[str, dict]:
    """Accepts what Excel saves: UTF-8 BOM, ';' separator and decimal commas (French locale)."""
    if not path.exists():
        return {}
    text = path.read_text(encoding="utf-8-sig")
    if not text.strip():
        return {}
    delimiter = ";" if text.splitlines()[0].count(";") > text.splitlines()[0].count(",") else ","
    rows = {}
    for r in csv.DictReader(text.splitlines(), delimiter=delimiter):
        r = {k.strip(): (v or "").strip().replace(",", ".") for k, v in r.items() if k}
        if r.get("manual_minutes"):
            rows[r["scenario"]] = r
    return rows


def report(rows: list[dict], baseline: dict[str, dict], settings: Settings) -> str:
    def mean(key: str) -> float | None:
        vals = [r[key] for r in rows if r.get(key) is not None]
        return round(statistics.mean(vals), 3) if vals else None

    lines = [
        f"# Meal-planner eval, {dt.date.today().isoformat()}",
        "",
        f"Model `{settings.llm_model}` ({settings.llm_provider}), prompts {rows[0]['prompt_versions']}, "
        f"recipe MCP: {'yes' if settings.recipe_mcp_url else 'no'}",
        "",
        "| scenario | seconds | meals ok | perishable used | urgent used | to buy | manual min |",
        "|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        manual = baseline.get(r["scenario"], {}).get("manual_minutes", "")
        lines.append(
            f"| {r['scenario']} | {r['seconds']} | {'yes' if r['meals_ok'] else 'NO'} | {r['perishable_used']} "
            f"| {r['urgent_used_count']}/{r['urgent_total']} | {r['shopping_items']} | {manual} |"
        )
    lines += ["", f"**Mean**: {mean('seconds')} s per plan, perishable used {mean('perishable_used')}, "
              f"urgent used {mean('urgent_used')}, valid plans "
              f"{sum(r['meals_ok'] for r in rows)}/{len(rows)}."]
    timed = [r for r in rows if r["scenario"] in baseline]
    if timed:
        agent_min = statistics.mean(r["seconds"] for r in timed) / 60
        manual_min = statistics.mean(float(baseline[r["scenario"]]["manual_minutes"]) for r in timed)
        manual_urgent = sum(int(float(baseline[r["scenario"]]["manual_urgent_used"] or 0)) for r in timed)
        agent_urgent = sum(r["urgent_used_count"] for r in timed)
        lines.append(
            f"**vs manual** ({len(timed)} scenarios): {agent_min:.1f} min (agent, incl. review time = 0) "
            f"vs {manual_min:.1f} min by hand; urgent items used {agent_urgent} vs {manual_urgent}."
        )
    return "\n".join(lines) + "\n"


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", nargs="*", help="scenario ids")
    ap.add_argument("--days", type=int, default=None)
    ap.add_argument("--out", default=str(HERE / "results"))
    args = ap.parse_args()
    safe_console()
    load_dotenv()

    settings = Settings()
    days = args.days or settings.days
    scenarios = yaml.safe_load((HERE / "scenarios.yaml").read_text(encoding="utf-8"))
    if args.only:
        scenarios = [s for s in scenarios if s["id"] in args.only]
    llm = make_llm(settings)
    today = dt.date.today()

    rows = []
    for sc in scenarios:
        print(f"[{sc['id']}] {sc['description']}...", flush=True)
        try:
            row = await run_one(sc, settings, llm, days, today)
        except Exception as exc:  # one bad run must not kill a 30-minute eval
            print(f"  failed: {exc}", file=sys.stderr)
            continue
        print(f"  {row['seconds']}s, urgent used {row['urgent_used_count']}/{row['urgent_total']}")
        rows.append(row)
    if not rows:
        sys.exit("no successful run")

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M")
    (out / f"eval-{stamp}.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")
    md = report(rows, load_baseline(HERE / "manual_baseline.csv"), settings)
    (out / f"eval-{stamp}.md").write_text(md, encoding="utf-8")
    print("\n" + md)


if __name__ == "__main__":
    asyncio.run(main())

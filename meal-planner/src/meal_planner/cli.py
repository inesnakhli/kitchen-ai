"""Command line entry point.

    meal-planner pantry add "chicken thighs" 600 g --expires 2026-12-12
    meal-planner pantry list
    meal-planner plan --days 5
    meal-planner shopping list
"""

import argparse
import asyncio
import json
import sys
import time
import uuid
from pathlib import Path

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from .config import Settings, load_dotenv, make_llm, safe_console
from .db import PantryDB
from .graph import build_graph, initial_state
from .mcp_tools import Toolbox, pantry_stdio_params


def _print_plan(plan: dict) -> None:
    for m in plan["meals"]:
        src = f"  [from: {m['recipe_source']}]" if m.get("recipe_source") else ""
        print(f"  Day {m['day']}: {m['name']}{src}\n          {', '.join(m['ingredients'])}")
    if plan.get("notes"):
        print(f"  Notes: {plan['notes']}")


async def run_plan(settings: Settings, days: int, auto_approve: bool) -> dict:
    async with Toolbox() as tb:
        await tb.connect("pantry", pantry_stdio_params(str(Path(settings.pantry_db).resolve())))
        if settings.recipe_mcp_url:
            try:
                await tb.connect("recipes", settings.recipe_mcp_url)
            except Exception as exc:  # recipe server is optional
                print(f"(recipe server unreachable at {settings.recipe_mcp_url}: {exc}; continuing without)")
        graph = build_graph(make_llm(settings), tb, settings, checkpointer=InMemorySaver())
        config = {"configurable": {"thread_id": str(uuid.uuid4())}}
        start = time.perf_counter()
        print(f"Planning {days} dinners with {settings.llm_model}... (CPU: expect 1-3 min)")
        result = await graph.ainvoke(initial_state(days, auto_approve), config)
        while result.get("__interrupt__"):
            payload = result["__interrupt__"][0].value
            print(f"\nProposed plan (revision {payload['revision']}):")
            _print_plan(payload["plan"])
            print(f"  To buy: {', '.join(payload['missing_preview']) or 'nothing'}")
            answer = input("\nApprove? [Enter = yes, or type what to change]: ").strip()
            decision = {"approved": answer.lower() in {"", "y", "yes"}, "feedback": answer}
            print("Working...")
            result = await graph.ainvoke(Command(resume=decision), config)
        elapsed = time.perf_counter() - start
    print("\nFinal plan:")
    _print_plan(result["plan"])
    print("\nShopping list:")
    for item in result.get("shopping") or []:
        print(f"  [{item['aisle']}] {item['name']} {item['quantity']}")
    print(f"\nDone in {elapsed:.0f}s, {result['revisions']} revision(s).")
    return result


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="meal-planner")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_plan = sub.add_parser("plan", help="plan the week's dinners and fill the shopping list")
    p_plan.add_argument("--days", type=int, default=None)
    p_plan.add_argument("--auto-approve", action="store_true")

    p_pantry = sub.add_parser("pantry", help="manage the pantry")
    psub = p_pantry.add_subparsers(dest="action", required=True)
    psub.add_parser("list")
    p_add = psub.add_parser("add")
    p_add.add_argument("name")
    p_add.add_argument("quantity", type=float, nargs="?", default=1)
    p_add.add_argument("unit", nargs="?", default="")
    p_add.add_argument("--expires", help="YYYY-MM-DD")
    p_rm = psub.add_parser("remove")
    p_rm.add_argument("name")
    p_load = psub.add_parser("load", help="replace the pantry with a JSON list of items")
    p_load.add_argument("file")

    p_shop = sub.add_parser("shopping", help="show or clear the shopping list")
    p_shop.add_argument("action", choices=["list", "clear"])

    args = parser.parse_args(argv)
    safe_console()
    load_dotenv()
    settings = Settings()
    db = PantryDB(settings.pantry_db)

    if args.cmd == "plan":
        asyncio.run(run_plan(settings, args.days or settings.days, args.auto_approve))
    elif args.cmd == "pantry":
        if args.action == "list":
            for i in db.list_pantry():
                print(f"{i['name']:<25} {i['quantity']:>6g} {i['unit']:<6} {i['expires_on'] or ''}")
        elif args.action == "add":
            db.upsert_item(args.name, args.quantity, args.unit, args.expires)
        elif args.action == "remove":
            if not db.remove_item(args.name):
                sys.exit(f"not found: {args.name}")
        elif args.action == "load":
            db.replace_pantry(json.loads(Path(args.file).read_text(encoding="utf-8")))
    elif args.cmd == "shopping":
        if args.action == "list":
            for i in db.list_shopping():
                print(f"[{i['aisle']}] {i['name']} {i['quantity']}")
        else:
            print(f"removed {db.clear_shopping()} items")


if __name__ == "__main__":
    main()

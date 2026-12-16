"""LangGraph multi-agent workflow (supervisor pattern).

    START -> load_context -> supervisor --> planner  --+
                                 ^     |-> review   --+   (human-in-the-loop via interrupt)
                                 |     |-> shopper  --+
                                 +---------------------+    supervisor -> END when done

- load_context : reads the pantry (and candidate recipes, if the recipe MCP server is connected)
- planner      : LLM agent, writes the meal plan (structured output)
- review       : pauses the graph until the user approves or gives feedback
- shopper      : diff plan vs pantry in code, LLM turns the gaps into a shopping list,
                 written back through MCP
- supervisor   : decides the next step from the state. Rule-based on purpose: with 1-4B
                 models an LLM router adds latency and errors for no gain (see docs/adr/0002).
"""

import datetime as dt
import operator
from typing import Annotated, Any, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from . import ingredients
from .config import Settings
from .mcp_tools import Toolbox, ToolError
from .models import MealPlan, ShoppingItem, ShoppingList
from .prompts import load_prompt


class PlannerState(TypedDict, total=False):
    days: int
    today: str
    auto_approve: bool
    pantry: list[dict]
    candidates: list[dict]
    plan: dict | None
    feedback: str
    approved: bool
    revisions: int
    missing: list[str]
    shopping: list[dict] | None
    next: str
    prompt_versions: dict[str, str]
    log: Annotated[list[str], operator.add]


def initial_state(days: int, auto_approve: bool = False, today: str | None = None) -> PlannerState:
    return {
        "days": days,
        "today": today or dt.date.today().isoformat(),
        "auto_approve": auto_approve,
        "revisions": 0,
        "log": [],
    }


# --- formatting helpers (prompt inputs) -----------------------------------
def pantry_text(pantry: list[dict]) -> str:
    if not pantry:
        return "(empty)"
    return "\n".join(
        f"- {i['name']} | {i.get('quantity', '')} {i.get('unit', '')}".rstrip()
        + f" | {i.get('expires_on') or 'no date'}"
        for i in pantry
    )


def candidates_text(candidates: list[dict]) -> str:
    if not candidates:
        return "(none)"
    lines = []
    for c in candidates:
        ing = c.get("ingredients", [])
        ing = ", ".join(ing[:10]) if isinstance(ing, list) else str(ing)[:200]
        lines.append(f"- {c.get('title', '?')}: {ing}")
    return "\n".join(lines)


def meals_text(plan: dict | None) -> str:
    if not plan:
        return "(none)"
    return "\n".join(f"Day {m['day']}: {m['name']} ({', '.join(m['ingredients'])})" for m in plan["meals"])


def all_ingredients(plan: dict) -> list[str]:
    return [i for m in plan["meals"] for i in m["ingredients"]]


def clean_plan(plan: MealPlan, days: int) -> MealPlan:
    """Small models sometimes return extra days, blank names or 15 ingredients: normalize."""
    meals = sorted(plan.meals, key=lambda m: m.day)[:days]
    for n, meal in enumerate(meals, start=1):
        meal.day = n
        meal.ingredients = [i.strip() for i in meal.ingredients if i.strip()][:8]
    return MealPlan(meals=meals, notes=plan.notes)


def reconcile(items: list[ShoppingItem], missing: list[str]) -> list[ShoppingItem]:
    """Keep only items matching a missing ingredient; add back any the LLM forgot."""
    out: list[ShoppingItem] = []
    covered: set[str] = set()
    for item in items:
        target = next((m for m in missing if ingredients.matches(item.name, m)), None)
        if target and target not in covered:
            covered.add(target)
            out.append(item)
    out += [ShoppingItem(name=m) for m in missing if m not in covered]
    return out


# --- graph -----------------------------------------------------------------
def build_graph(llm: Any, toolbox: Toolbox, settings: Settings, checkpointer: Any = None):
    planner_prompt = load_prompt("planner")
    shopper_prompt = load_prompt("shopper")

    async def load_context(state: PlannerState) -> dict:
        pantry = (await toolbox.call("list_pantry"))["items"]
        candidates: list[dict] = []
        log = [f"load_context: {len(pantry)} pantry items"]
        if toolbox.has("search_recipes") and pantry:
            query = ", ".join(i["name"] for i in pantry[:5])  # soonest-expiring first
            try:
                candidates = (await toolbox.call("search_recipes", query=query, k=6)).get("results", [])
                log.append(f"load_context: {len(candidates)} candidate recipes for '{query}'")
            except ToolError as exc:
                log.append(f"load_context: recipe search failed ({exc}), planning without candidates")
        return {
            "pantry": pantry,
            "candidates": candidates,
            "prompt_versions": {"planner": planner_prompt.version, "shopper": shopper_prompt.version},
            "log": log,
        }

    async def supervisor(state: PlannerState) -> dict:
        rejected = bool(state.get("feedback")) and not state.get("approved")
        if rejected and state.get("revisions", 0) >= settings.max_revisions:
            return {"approved": True, "feedback": "", "next": "shopper",
                    "log": ["supervisor: revision limit reached, keeping last plan"]}
        if not state.get("plan") or rejected:
            nxt = "planner"
        elif not state.get("approved"):
            nxt = "review"
        elif state.get("shopping") is None:
            nxt = "shopper"
        else:
            nxt = "end"
        return {"next": nxt, "log": [f"supervisor -> {nxt}"]}

    async def planner(state: PlannerState) -> dict:
        feedback = state.get("feedback", "")
        fb_text = (
            f"\nThe user rejected the previous plan. Previous plan:\n{meals_text(state.get('plan'))}\n"
            f"User feedback, apply it: {feedback}\n"
            if feedback else ""
        )
        messages = planner_prompt.messages(
            days=state["days"],
            today=state["today"],
            pantry=pantry_text(state.get("pantry", [])),
            candidates=candidates_text(state.get("candidates", [])),
            feedback=fb_text,
        )
        raw = await llm.with_structured_output(MealPlan, method=settings.method).ainvoke(messages)
        plan = clean_plan(raw, state["days"])
        log = [f"planner: {len(plan.meals)} meals (revision {state.get('revisions', 0) + 1})"]
        if len(plan.meals) < state["days"]:
            log.append(f"planner: WARNING only {len(plan.meals)}/{state['days']} meals returned")
        return {"plan": plan.model_dump(), "feedback": "", "revisions": state.get("revisions", 0) + 1, "log": log}

    async def review(state: PlannerState) -> dict:
        if state.get("auto_approve"):
            return {"approved": True, "log": ["review: auto-approved"]}
        pantry_names = [p["name"] for p in state.get("pantry", [])]
        decision = interrupt({
            "plan": state["plan"],
            "missing_preview": ingredients.missing(all_ingredients(state["plan"]), pantry_names),
            "revision": state.get("revisions", 0),
        })
        if isinstance(decision, dict):
            approved, feedback = bool(decision.get("approved")), str(decision.get("feedback", "")).strip()
        else:
            text = str(decision).strip()
            approved, feedback = text.lower() in {"", "y", "yes", "ok"}, text
        if not approved and not feedback:
            feedback = "Propose different meals."
        return {"approved": approved, "feedback": "" if approved else feedback,
                "log": [f"review: {'approved' if approved else 'rejected: ' + feedback}"]}

    async def shopper(state: PlannerState) -> dict:
        plan = state["plan"]
        pantry_names = [p["name"] for p in state.get("pantry", [])]
        missing = ingredients.missing(all_ingredients(plan), pantry_names)
        if not missing:
            return {"missing": [], "shopping": [], "log": ["shopper: nothing to buy"]}
        messages = shopper_prompt.messages(
            days=state["days"], people=settings.people, meals=meals_text(plan),
            missing="\n".join(f"- {m}" for m in missing),
        )
        raw = await llm.with_structured_output(ShoppingList, method=settings.method).ainvoke(messages)
        items = reconcile(raw.items, missing)
        await toolbox.call("add_to_shopping_list", items=[i.model_dump() for i in items])
        return {"missing": missing, "shopping": [i.model_dump() for i in items],
                "log": [f"shopper: {len(items)} items added to shopping list"]}

    g = StateGraph(PlannerState)
    g.add_node("load_context", load_context)
    g.add_node("supervisor", supervisor)
    g.add_node("planner", planner)
    g.add_node("review", review)
    g.add_node("shopper", shopper)
    g.add_edge(START, "load_context")
    g.add_edge("load_context", "supervisor")
    g.add_conditional_edges(
        "supervisor",
        lambda s: s["next"],
        {"planner": "planner", "review": "review", "shopper": "shopper", "end": END},
    )
    for worker in ("planner", "review", "shopper"):
        g.add_edge(worker, "supervisor")
    return g.compile(checkpointer=checkpointer)

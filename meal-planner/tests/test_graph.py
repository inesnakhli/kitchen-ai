from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command
from mcp.server.mcpserver import MCPServer

from meal_planner.graph import build_graph, clean_plan, initial_state, reconcile
from meal_planner.mcp_tools import Toolbox
from meal_planner.models import MealPlan, ShoppingItem
from meal_planner.pantry_server import build_server

from conftest import PLAN_A, PLAN_B, FakeLLM

CFG = {"configurable": {"thread_id": "t1"}}


async def test_human_in_the_loop_reject_then_approve(db, settings):
    llm = FakeLLM(
        MealPlan=[PLAN_A, PLAN_B],
        ShoppingList=[{"items": [
            {"name": "coconut milk", "quantity": "1 can", "aisle": "pantry"},
            {"name": "pasta", "quantity": "500 g", "aisle": "pantry"},
            {"name": "unicorn", "quantity": "1", "aisle": "other"},  # hallucination, must be dropped
        ]}],
    )
    async with Toolbox() as tb:
        await tb.connect("pantry", build_server(db))
        graph = build_graph(llm, tb, settings, checkpointer=InMemorySaver())

        out = await graph.ainvoke(initial_state(2, today="2026-12-10"), CFG)
        payload = out["__interrupt__"][0].value
        assert payload["revision"] == 1
        assert payload["missing_preview"] == ["soy sauce", "eggs"]

        out = await graph.ainvoke(Command(resume={"approved": False, "feedback": "no eggs please"}), CFG)
        assert out["__interrupt__"][0].value["revision"] == 2
        replan_prompt = llm.calls[1][1][1][1]
        assert "no eggs please" in replan_prompt and "Chicken rice bowl" in replan_prompt

        out = await graph.ainvoke(Command(resume={"approved": True}), CFG)

    assert "__interrupt__" not in out
    assert out["plan"]["meals"][0]["name"] == "Chicken curry"
    names = [i["name"] for i in out["shopping"]]
    assert names == ["coconut milk", "pasta", "parmesan"]  # parmesan added back, unicorn dropped
    assert {i["name"] for i in db.list_shopping()} == set(names)
    assert out["prompt_versions"] == {"planner": "1.0.0", "shopper": "1.0.0"}


async def test_auto_approve_uses_recipe_candidates(db, settings):
    recipes = MCPServer("recipes")

    @recipes.tool()
    def search_recipes(query: str, k: int = 5) -> dict:
        return {"results": [{"id": "r1", "title": "Courgette fritters", "ingredients": ["courgette", "eggs"]}]}

    llm = FakeLLM(MealPlan=[PLAN_A], ShoppingList=[{"items": []}])
    async with Toolbox() as tb:
        await tb.connect("pantry", build_server(db))
        await tb.connect("recipes", recipes)
        graph = build_graph(llm, tb, settings)
        out = await graph.ainvoke(initial_state(2, auto_approve=True, today="2026-12-10"))

    planner_user_msg = llm.calls[0][1][1][1]
    assert "Courgette fritters" in planner_user_msg
    assert "chicken thighs | 600.0 g | 2026-12-12" in planner_user_msg
    assert [i["name"] for i in out["shopping"]] == ["soy sauce", "eggs"]
    assert any("supervisor -> end" in line for line in out["log"])


async def test_revision_limit_keeps_last_plan(db, settings):
    settings.max_revisions = 1
    llm = FakeLLM(MealPlan=[PLAN_A], ShoppingList=[{"items": []}])
    async with Toolbox() as tb:
        await tb.connect("pantry", build_server(db))
        graph = build_graph(llm, tb, settings, checkpointer=InMemorySaver())
        await graph.ainvoke(initial_state(2), CFG)
        out = await graph.ainvoke(Command(resume={"approved": False, "feedback": "again"}), CFG)
    assert "__interrupt__" not in out
    assert any("revision limit" in line for line in out["log"])


def test_clean_plan_truncates_and_renumbers():
    raw = MealPlan(meals=[
        {"day": 3, "name": "c", "ingredients": ["x"]},
        {"day": 1, "name": "a", "ingredients": [" y ", "", *[f"i{n}" for n in range(10)]]},
        {"day": 2, "name": "b", "ingredients": ["z"]},
    ])
    plan = clean_plan(raw, 2)
    assert [(m.day, m.name) for m in plan.meals] == [(1, "a"), (2, "b")]
    assert plan.meals[0].ingredients[0] == "y" and len(plan.meals[0].ingredients) == 8


def test_reconcile():
    items = [ShoppingItem(name="Eggs", quantity="6"), ShoppingItem(name="eggs", quantity="12")]
    out = reconcile(items, ["eggs", "milk"])
    assert [(i.name, i.quantity) for i in out] == [("Eggs", "6"), ("milk", "")]

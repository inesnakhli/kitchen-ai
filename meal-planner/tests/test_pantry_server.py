import pytest

from meal_planner.mcp_tools import Toolbox, ToolError, pantry_stdio_params
from meal_planner.pantry_server import build_server


async def test_tools_in_process(db):
    async with Toolbox() as tb:
        tools = await tb.connect("pantry", build_server(db))
        assert {"list_pantry", "add_to_shopping_list", "clear_shopping_list"} <= set(tools)

        items = (await tb.call("list_pantry"))["items"]
        assert [i["name"] for i in items] == ["chicken thighs", "courgette", "rice"]  # expiry order

        await tb.call("add_pantry_item", name="Feta", quantity=200, unit="g", expires_on="2026-12-11")
        assert (await tb.call("list_pantry"))["items"][0]["name"] == "Feta"
        assert (await tb.call("remove_pantry_item", name="feta"))["removed"] is True

        res = await tb.call("add_to_shopping_list", items=[{"name": "eggs", "quantity": "6", "aisle": "dairy"}])
        assert res["added"] == 1 and res["items"][0]["aisle"] == "dairy"
        assert (await tb.call("clear_shopping_list"))["removed"] == 1


async def test_invalid_arguments_raise(db):
    async with Toolbox() as tb:
        await tb.connect("pantry", build_server(db))
        with pytest.raises(ToolError):
            await tb.call("add_to_shopping_list", items=[{"name": "x", "aisle": "garden"}])
        with pytest.raises(ToolError, match="unknown tool"):
            await tb.call("nope")


async def test_stdio_subprocess(db):
    """Same server, spawned as a real subprocess over stdio, as in production."""
    async with Toolbox() as tb:
        await tb.connect("pantry", pantry_stdio_params(db.path))
        assert len((await tb.call("list_pantry"))["items"]) == 3

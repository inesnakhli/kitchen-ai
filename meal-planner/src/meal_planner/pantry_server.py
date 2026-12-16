"""MCP server exposing the fridge/pantry and the shopping list.

Any MCP client can use it: the LangGraph agents in this repo, Claude Desktop, an IDE...

    PANTRY_DB=pantry.db python -m meal_planner.pantry_server                 # stdio (default)
    MCP_TRANSPORT=streamable-http MCP_PORT=8002 python -m meal_planner.pantry_server
"""

import os

from mcp.server.mcpserver import MCPServer

from .db import PantryDB
from .models import ShoppingItem


def build_server(db: PantryDB) -> MCPServer:
    mcp = MCPServer(
        "pantry",
        instructions="Home fridge/pantry inventory and shopping list. Dates are ISO (YYYY-MM-DD).",
    )

    @mcp.tool()
    def list_pantry() -> dict:
        """List everything in the fridge and pantry, soonest expiry first."""
        return {"items": db.list_pantry()}

    @mcp.tool()
    def add_pantry_item(name: str, quantity: float = 1, unit: str = "", expires_on: str | None = None) -> dict:
        """Add an item to the pantry, or update it if it already exists."""
        return {"item": db.upsert_item(name, quantity, unit, expires_on)}

    @mcp.tool()
    def remove_pantry_item(name: str) -> dict:
        """Remove an item from the pantry (used up or thrown away)."""
        return {"removed": db.remove_item(name)}

    @mcp.tool()
    def get_shopping_list() -> dict:
        """Return the current shopping list, grouped by aisle."""
        return {"items": db.list_shopping()}

    @mcp.tool()
    def add_to_shopping_list(items: list[ShoppingItem]) -> dict:
        """Add items to the shopping list. Existing items get their quantity updated."""
        added = db.add_shopping([i.model_dump() for i in items])
        return {"added": added, "items": db.list_shopping()}

    @mcp.tool()
    def clear_shopping_list() -> dict:
        """Empty the shopping list (after shopping)."""
        return {"removed": db.clear_shopping()}

    return mcp


def main() -> None:
    server = build_server(PantryDB(os.environ.get("PANTRY_DB", "pantry.db")))
    transport = os.environ.get("MCP_TRANSPORT", "stdio")
    if transport == "stdio":
        server.run("stdio")
    else:
        server.run(
            "streamable-http",
            host=os.environ.get("MCP_HOST", "127.0.0.1"),
            port=int(os.environ.get("MCP_PORT", "8002")),
        )


if __name__ == "__main__":
    main()

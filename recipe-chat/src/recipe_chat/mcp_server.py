"""MCP server in front of the recipe API, so any agent (meal-planner, Claude Desktop...) can search my recipes.

    RECIPE_API_URL=http://localhost:8000 python -m recipe_chat.mcp_server                       # stdio
    MCP_TRANSPORT=streamable-http MCP_PORT=8001 python -m recipe_chat.mcp_server                # http://localhost:8001/mcp
"""

import os
from collections.abc import Callable

import httpx
from mcp.server.mcpserver import MCPServer


def build_server(client_factory: Callable[[], httpx.AsyncClient]) -> MCPServer:
    mcp = MCPServer("recipes", instructions="Search and read recipes from my personal recipe collection.")

    @mcp.tool()
    async def search_recipes(query: str, k: int = 5) -> dict:
        """Find recipes by ingredients or dish description, e.g. 'courgette, feta' or 'quick vegan curry'."""
        async with client_factory() as client:
            resp = await client.get("/search", params={"q": query, "k": k})
            resp.raise_for_status()
            results = resp.json()["results"]
        # Trim what goes back to the agent: small models have small context windows.
        return {"results": [{k_: r[k_] for k_ in ("id", "title", "ingredients", "score")} for r in results]}

    @mcp.tool()
    async def get_recipe(recipe_id: str) -> dict:
        """Full recipe (ingredients and steps) by id, as returned by search_recipes."""
        async with client_factory() as client:
            resp = await client.get(f"/recipes/{recipe_id}")
            resp.raise_for_status()
            return resp.json()

    @mcp.tool()
    async def ask_recipes(question: str) -> dict:
        """Ask a cooking question answered from my recipes, with citations. Slow on CPU (30-90 s)."""
        async with client_factory() as client:
            resp = await client.post("/ask", json={"question": question})
            resp.raise_for_status()
            return resp.json()

    return mcp


def main() -> None:
    api_url = os.environ.get("RECIPE_API_URL", "http://localhost:8000")
    server = build_server(lambda: httpx.AsyncClient(base_url=api_url, timeout=600))
    if os.environ.get("MCP_TRANSPORT", "stdio") == "stdio":
        server.run("stdio")
    else:
        server.run(
            "streamable-http",
            host=os.environ.get("MCP_HOST", "127.0.0.1"),
            port=int(os.environ.get("MCP_PORT", "8001")),
        )


if __name__ == "__main__":
    main()

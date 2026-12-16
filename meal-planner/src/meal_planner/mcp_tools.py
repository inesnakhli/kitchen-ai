"""Thin MCP client layer: keeps sessions open for one run and routes calls by tool name."""

import json
import sys
from contextlib import AsyncExitStack
from typing import Any

from mcp import Client, StdioServerParameters


class ToolError(RuntimeError):
    pass


def pantry_stdio_params(db_path: str) -> StdioServerParameters:
    """Launch the pantry MCP server as a subprocess speaking stdio."""
    return StdioServerParameters(
        command=sys.executable,
        args=["-m", "meal_planner.pantry_server"],
        env={"PANTRY_DB": db_path, "MCP_TRANSPORT": "stdio"},
    )


def _decode(result: Any) -> Any:
    if result.is_error:
        text = " ".join(getattr(c, "text", "") for c in result.content)
        raise ToolError(text or "tool call failed")
    if result.structured_content is not None:
        sc = result.structured_content
        return sc["result"] if set(sc) == {"result"} else sc
    texts = [c.text for c in result.content if getattr(c, "type", "") == "text"]
    if not texts:
        return None
    try:
        return json.loads(texts[0]) if len(texts) == 1 else [json.loads(t) for t in texts]
    except json.JSONDecodeError:
        return texts[0]


class Toolbox:
    """`async with Toolbox() as tb: await tb.connect(...); await tb.call("list_pantry")`.

    `server` is anything `mcp.Client` accepts: a URL (streamable HTTP), StdioServerParameters,
    or an MCPServer instance (in-process, used by the tests).
    """

    def __init__(self) -> None:
        self._stack = AsyncExitStack()
        self._owner: dict[str, Client] = {}
        self.servers: list[str] = []

    async def __aenter__(self) -> "Toolbox":
        await self._stack.__aenter__()
        return self

    async def __aexit__(self, *exc: Any) -> None:
        await self._stack.__aexit__(*exc)

    async def connect(self, name: str, server: Any) -> list[str]:
        client = await self._stack.enter_async_context(Client(server))
        tools = [t.name for t in (await client.list_tools()).tools]
        for tool in tools:
            self._owner[tool] = client
        self.servers.append(name)
        return tools

    def has(self, tool: str) -> bool:
        return tool in self._owner

    async def call(self, tool: str, **arguments: Any) -> Any:
        if tool not in self._owner:
            raise ToolError(f"unknown tool {tool!r}; connected servers: {self.servers}")
        return _decode(await self._owner[tool].call_tool(tool, arguments))

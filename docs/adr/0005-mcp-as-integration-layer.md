# ADR 0005: MCP as the integration layer between projects

**Status**: accepted

## Context

The meal-planner needs the pantry (its own data) and recipes (the recipe-chat project). The alternatives are
direct Python imports, ad-hoc REST calls, or MCP servers.

## Decision

Every capability an agent uses is an MCP server:

- `pantry` (meal-planner): stdio transport, launched as a subprocess by the agent;
- `recipes` (recipe-chat): streamable HTTP transport, running in Docker Compose next to the API.

The agent side uses one small `Toolbox` class built on the official `mcp` Python SDK (v2) `Client`, which
accepts a URL, stdio parameters, or an in-process server for tests.

## Consequences

- The projects are decoupled: meal-planner has no dependency on recipe-chat's code or database.
- Any MCP client can reuse the same tools: Claude Desktop can read my pantry, an IDE agent can search my recipes.
- The tests run both servers in-process, with no subprocess or network, through the same client code path.
- There is a small cost per call (JSON-RPC serialization), which is negligible next to LLM latency.

# ADR 0002: Structured output over free tool calling, rule-based supervisor

**Status**: accepted

## Context

The classic multi-agent design gives each agent the tools and lets the LLM decide when to call them
(ReAct), with an LLM supervisor routing between agents. With 1-4B models on CPU, that design fails in
practice:

- tool-call JSON is often malformed, or the model loops calling the same tool;
- every routing decision costs an extra LLM call, 10-30 s on this hardware;
- errors compound across steps.

## Decision

1. **Agents return Pydantic schemas** (`MealPlan`, `ShoppingList`) through
   `with_structured_output(method="json_schema")`. Ollama turns the schema into a grammar and constrains
   decoding, so the output is always valid JSON with the right fields.
2. **MCP tools are called by graph nodes, not chosen by the LLM.** `load_context` reads the pantry and
   searches recipes; `shopper` writes the list. The tools are still real MCP tools, and any MCP client
   (Claude Desktop, an IDE agent) can use them freely.
3. **Deterministic work stays in code**: the pantry-vs-plan diff, deduplication, filtering hallucinated
   shopping items.
4. **The supervisor is a rule-based node** that reads the state (plan? approved? list written?) and routes.
   It also enforces the revision cap.

## Consequences

- The plan schema is always valid JSON. A plan can still be bad, and the eval measures that.
- A 5-day plan takes 2 LLM calls (plan + list) plus 1 per revision, instead of 6-10.
- Less autonomy: the agents cannot decide to call a tool they were not wired to. To give them that with a
  stronger model, swap the planner node for `create_react_agent` over the same MCP tools; the rest of the
  graph stays the same.

import pytest

from meal_planner.config import Settings
from meal_planner.db import PantryDB


class _Runner:
    def __init__(self, parent: "FakeLLM", schema: type) -> None:
        self.parent, self.schema = parent, schema

    async def ainvoke(self, messages):
        self.parent.calls.append((self.schema.__name__, messages))
        queue = self.parent.responses[self.schema.__name__]
        if not queue:
            raise AssertionError(f"unexpected extra {self.schema.__name__} call")
        return self.schema.model_validate(queue.pop(0))


class FakeLLM:
    """Scripted stand-in for ChatOllama: returns queued responses per output schema."""

    def __init__(self, **responses: list[dict]) -> None:
        self.responses = responses
        self.calls: list[tuple[str, list]] = []

    def with_structured_output(self, schema, **_kwargs):
        return _Runner(self, schema)


@pytest.fixture
def db(tmp_path) -> PantryDB:
    d = PantryDB(tmp_path / "pantry.db")
    d.replace_pantry([
        {"name": "chicken thighs", "quantity": 600, "unit": "g", "expires_on": "2026-12-12"},
        {"name": "courgette", "quantity": 2, "expires_on": "2026-12-13"},
        {"name": "rice", "quantity": 1, "unit": "kg"},
    ])
    return d


@pytest.fixture
def settings(tmp_path) -> Settings:
    return Settings(llm_provider="ollama", llm_model="fake", pantry_db=str(tmp_path / "pantry.db"),
                    recipe_mcp_url=None, days=2, people=2)


PLAN_A = {"meals": [
    {"day": 1, "name": "Chicken rice bowl", "ingredients": ["chicken thighs", "rice", "soy sauce"]},
    {"day": 2, "name": "Courgette omelette", "ingredients": ["courgette", "eggs", "salt"]},
]}
PLAN_B = {"meals": [
    {"day": 1, "name": "Chicken curry", "ingredients": ["chicken thighs", "rice", "coconut milk"]},
    {"day": 2, "name": "Courgette pasta", "ingredients": ["courgettes", "pasta", "parmesan"]},
]}

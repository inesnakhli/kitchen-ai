"""Pydantic schemas shared by the MCP server and the agents.

The agents ask the LLM for these schemas with constrained JSON decoding
(Ollama `format=<json schema>`), which small models follow far more reliably
than free-form tool calling.
"""

from typing import Literal

from pydantic import BaseModel, Field

Aisle = Literal["produce", "dairy", "meat_fish", "bakery", "pantry", "frozen", "other"]


class Meal(BaseModel):
    day: int = Field(description="Day number, starting at 1")
    name: str = Field(description="Short dish name")
    ingredients: list[str] = Field(description="Ingredient names only, no quantities, max 8")
    recipe_source: str | None = Field(
        default=None, description="Title of the candidate recipe this meal is based on, if any"
    )


class MealPlan(BaseModel):
    meals: list[Meal]
    notes: str = Field(default="", description="One sentence explaining the plan")


class ShoppingItem(BaseModel):
    name: str
    quantity: str = Field(default="", description="Free text, e.g. '500 g' or '2'")
    aisle: Aisle = "other"


class ShoppingList(BaseModel):
    items: list[ShoppingItem]

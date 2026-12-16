"""HTTP API.  uvicorn recipe_chat.api:app --port 8000"""

from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Query, Request
from pydantic import BaseModel, Field

from .rag import RecipeRAG, build_rag


class AskRequest(BaseModel):
    question: str = Field(min_length=3, max_length=500)
    k: int | None = Field(default=None, ge=1, le=10)


def create_app(rag: RecipeRAG | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if getattr(app.state, "rag", None) is None:
            app.state.rag = build_rag()
        yield

    app = FastAPI(title="recipe-chat", version="0.1.0", lifespan=lifespan)
    app.state.rag = rag

    def _rag(request: Request) -> RecipeRAG:
        return request.app.state.rag

    # Sync handlers: FastAPI runs them in a thread pool, so slow CPU generation does not block /health.
    @app.get("/health")
    def health(request: Request) -> dict:
        return {"status": "ok", "recipes": _rag(request).store.count()}

    @app.get("/search")
    def search(request: Request, q: str = Query(min_length=2), k: int = Query(5, ge=1, le=20)) -> dict:
        return {"results": _rag(request).search(q, k)}

    @app.post("/ask")
    def ask(request: Request, body: AskRequest) -> dict:
        return _rag(request).ask(body.question, body.k)

    @app.get("/recipes/{recipe_id}")
    def get_recipe(request: Request, recipe_id: str) -> dict:
        recipe = _rag(request).store.get(recipe_id)
        if recipe is None:
            raise HTTPException(404, f"recipe {recipe_id} not found")
        return recipe.to_dict()

    return app


app = create_app()

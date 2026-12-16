"""Vector stores: PostgreSQL + pgvector (real), in-memory numpy (tests)."""

import json
from typing import Protocol

import numpy as np
import psycopg
from pgvector.psycopg import register_vector

from .models import Recipe


class VectorStore(Protocol):
    def init(self) -> None: ...
    def upsert(self, recipes: list[Recipe], vectors: list[list[float]]) -> int: ...
    def search(self, vector: list[float], k: int) -> list[tuple[Recipe, float]]: ...
    def get(self, recipe_id: str) -> Recipe | None: ...
    def count(self) -> int: ...


def _row_to_recipe(row: tuple) -> Recipe:
    rid, title, ingredients, directions, source = row[:5]
    return Recipe(id=rid, title=title, ingredients=ingredients, directions=directions, source=source or "")


class PgVectorStore:
    """One table, cosine distance, HNSW index (good recall, no training step, fine for a few thousand rows)."""

    def __init__(self, dsn: str, dim: int):
        self.dsn, self.dim = dsn, dim

    def _connect(self) -> psycopg.Connection:
        conn = psycopg.connect(self.dsn, autocommit=True)
        register_vector(conn)
        return conn

    def init(self) -> None:
        with psycopg.connect(self.dsn, autocommit=True) as conn:
            conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
        with self._connect() as conn:
            conn.execute(
                f"""CREATE TABLE IF NOT EXISTS recipes (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    ingredients JSONB NOT NULL,
                    directions JSONB NOT NULL,
                    source TEXT,
                    embedding vector({self.dim}) NOT NULL
                )"""
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS recipes_embedding_hnsw ON recipes USING hnsw (embedding vector_cosine_ops)"
            )

    def upsert(self, recipes: list[Recipe], vectors: list[list[float]]) -> int:
        with self._connect() as conn, conn.cursor() as cur:
            cur.executemany(
                "INSERT INTO recipes (id, title, ingredients, directions, source, embedding) "
                "VALUES (%s, %s, %s, %s, %s, %s) ON CONFLICT (id) DO UPDATE SET "
                "title = EXCLUDED.title, ingredients = EXCLUDED.ingredients, directions = EXCLUDED.directions, "
                "source = EXCLUDED.source, embedding = EXCLUDED.embedding",
                [
                    (r.id, r.title, json.dumps(r.ingredients), json.dumps(r.directions), r.source, np.array(v))
                    for r, v in zip(recipes, vectors, strict=True)
                ],
            )
        return len(recipes)

    def search(self, vector: list[float], k: int) -> list[tuple[Recipe, float]]:
        q = np.array(vector)
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id, title, ingredients, directions, source, 1 - (embedding <=> %s) AS score "
                "FROM recipes ORDER BY embedding <=> %s LIMIT %s",
                (q, q, k),
            ).fetchall()
        return [(_row_to_recipe(r), float(r[5])) for r in rows]

    def get(self, recipe_id: str) -> Recipe | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT id, title, ingredients, directions, source FROM recipes WHERE id = %s", (recipe_id,)
            ).fetchone()
        return _row_to_recipe(row) if row else None

    def count(self) -> int:
        with self._connect() as conn:
            return conn.execute("SELECT count(*) FROM recipes").fetchone()[0]


class InMemoryStore:
    def __init__(self) -> None:
        self._recipes: dict[str, Recipe] = {}
        self._vectors: dict[str, np.ndarray] = {}

    def init(self) -> None:
        pass

    def upsert(self, recipes: list[Recipe], vectors: list[list[float]]) -> int:
        for r, v in zip(recipes, vectors, strict=True):
            vec = np.asarray(v, dtype=float)
            self._recipes[r.id], self._vectors[r.id] = r, vec / (np.linalg.norm(vec) or 1.0)
        return len(recipes)

    def search(self, vector: list[float], k: int) -> list[tuple[Recipe, float]]:
        q = np.asarray(vector, dtype=float)
        q = q / (np.linalg.norm(q) or 1.0)
        scored = sorted(((float(v @ q), rid) for rid, v in self._vectors.items()), reverse=True)[:k]
        return [(self._recipes[rid], s) for s, rid in scored]

    def get(self, recipe_id: str) -> Recipe | None:
        return self._recipes.get(recipe_id)

    def count(self) -> int:
        return len(self._recipes)

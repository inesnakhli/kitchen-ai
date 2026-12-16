"""Runs against a real PostgreSQL + pgvector when TEST_DATABASE_URL is set (CI does), skipped otherwise."""

import os

import pytest

from recipe_chat.ingest import ingest
from recipe_chat.store import PgVectorStore

from conftest import DIM, HashEmbedder

DSN = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not DSN, reason="TEST_DATABASE_URL not set")


def test_pgvector_roundtrip(recipes):
    import psycopg

    with psycopg.connect(DSN, autocommit=True) as conn:
        conn.execute("DROP TABLE IF EXISTS recipes")
    store = PgVectorStore(DSN, DIM)
    embedder = HashEmbedder()
    assert ingest(recipes, store, embedder) == 12
    assert ingest(recipes[:3], store, embedder) == 3  # upsert, no duplicates
    assert store.count() == 12

    hits = store.search(embedder.embed_query("courgettes and feta"), 3)
    assert hits[0][0].title == "Courgette and feta frittata"
    assert 0 < hits[0][1] <= 1 and hits[0][1] >= hits[1][1]
    assert store.get(hits[0][0].id).ingredients == recipes[0].ingredients
    assert store.get("missing") is None

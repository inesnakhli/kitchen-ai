import hashlib
import re
from pathlib import Path

import numpy as np
import pytest

from recipe_chat.ingest import ingest, load_markdown_dir
from recipe_chat.rag import RecipeRAG
from recipe_chat.store import InMemoryStore

ROOT = Path(__file__).parent.parent
DIM = 256


class HashEmbedder:
    """Deterministic bag-of-words embedder: lets retrieval be tested without Ollama."""

    def _vec(self, text: str) -> list[float]:
        v = np.zeros(DIM)
        for word in re.findall(r"[a-z]+", text.lower()):
            word = word[:-1] if word.endswith("s") and len(word) > 3 else word
            v[int(hashlib.md5(word.encode()).hexdigest(), 16) % DIM] += 1
        return v.tolist()

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._vec(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._vec(text)


class EchoGenerator:
    """Answers with the first source's title and citation, like a perfectly obedient model."""

    model = "echo"

    def __init__(self) -> None:
        self.messages: list[list[dict]] = []

    def generate(self, messages: list[dict]) -> str:
        self.messages.append(messages)
        first = re.search(r"^\[1\] (.+)$", messages[1]["content"], re.MULTILINE)
        return f"Try {first.group(1)} [1]." if first else "Nothing fits."


@pytest.fixture
def recipes():
    return load_markdown_dir(ROOT / "data" / "sample")


@pytest.fixture
def rag(recipes) -> RecipeRAG:
    store, embedder = InMemoryStore(), HashEmbedder()
    ingest(recipes, store, embedder)
    return RecipeRAG(store, embedder, EchoGenerator(), top_k=3)
